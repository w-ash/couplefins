from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request, Response
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from structlog.stdlib import get_logger

from src.application.chat.protocols import LLMClientProtocol
from src.application.runner import execute_use_case
from src.application.use_cases.service_tokens import (
    ServicePrincipal,
    authenticate_token,
)
from src.config.settings import get_settings
from src.domain.entities.person import Person
from src.domain.exceptions import (
    AuthenticationError,
    ChatUnavailableError,
    ForbiddenError,
    NotFoundError,
)
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.service_tokens import EXPIRES_HEADER
from src.infrastructure.auth.apple import AppleSignIn
from src.infrastructure.auth.tokens import decode_access_token
from src.interface.api.request_logging import PRINCIPAL_STATE_KEY

logger = get_logger()

_llm_client: LLMClientProtocol | None = None


def set_llm_client(client: LLMClientProtocol | None) -> None:
    global _llm_client  # ruff: ignore[global-statement]
    _llm_client = client


def is_chat_available() -> bool:
    return _llm_client is not None


async def get_current_user(request: Request) -> Person:
    settings = get_settings()
    token = request.cookies.get(settings.auth.cookie_name)
    if not token:
        raise AuthenticationError("Not authenticated")

    session = decode_access_token(token, settings.auth.jwt_secret)
    if session is None:
        raise AuthenticationError("Invalid or expired token")

    async def _lookup(uow: UnitOfWorkProtocol) -> Person:
        person = await uow.persons.get_by_id(session.person_id)
        if person is None:
            raise AuthenticationError("User not found")
        if person.session_version != session.session_version:
            raise AuthenticationError("This session has ended")
        return person

    return await execute_use_case(_lookup)


type CurrentUser = Annotated[Person, Depends(get_current_user)]


def get_llm_client() -> LLMClientProtocol:
    if _llm_client is None:
        raise ChatUnavailableError(
            "Chat is not available — no ANTHROPIC_API_KEY configured"
        )
    return _llm_client


def get_apple_sign_in() -> AppleSignIn:
    apple = get_settings().apple
    if not apple.configured:
        raise NotFoundError("Sign in with Apple is not configured")
    return AppleSignIn(apple)


def _credential(authorization: str | None) -> str:
    scheme, _, credential = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not credential.strip():
        raise AuthenticationError("A bearer token is required")
    return credential.strip()


async def authenticate_bearer(
    authorization: str | None, route: str
) -> ServicePrincipal:
    """Resolve an ``Authorization: Bearer cfns_...`` header value to its principal.

    Logs ``service_token_refused`` and raises ``AuthenticationError`` when the header is
    missing, malformed, or names a token that is unknown, revoked, or expired.
    """
    try:
        return await execute_use_case(
            authenticate_token, _credential(authorization), route
        )
    except AuthenticationError as e:
        logger.warning("service_token_refused", route=route, reason=str(e))
        raise


async def get_service_principal(
    request: Request, response: Response
) -> ServicePrincipal:
    """Resolve ``Authorization: Bearer cfns_...`` to its principal, on every request.

    Only the header counts: a session cookie never authenticates here, and a token in
    the URL is never read. A token inside its warning window gets the
    ``Couplefins-Token-Expires`` header on the response.
    """
    principal = await authenticate_bearer(
        request.headers.get("authorization"), request.url.path
    )
    setattr(request.state, PRINCIPAL_STATE_KEY, principal)
    if principal.expiring_soon:
        response.headers[EXPIRES_HEADER] = principal.expires_at.date().isoformat()
    return principal


# Declared by the one route every live token may read: the token's own record.
SELF_SCOPE = "token:self"

type ScopeCheck = Callable[[Request, Response], Awaitable[ServicePrincipal]]


def require_scope(scope: str) -> ScopeCheck:
    """A dependency that admits a token holding ``scope`` and refuses any other (403)."""

    async def check(request: Request, response: Response) -> ServicePrincipal:
        principal = await get_service_principal(request, response)
        if not principal.scopes:
            raise ForbiddenError("This token's role is retired")
        if scope != SELF_SCOPE and scope not in principal.scopes:
            raise ForbiddenError(f"This token lacks the {scope} scope")
        return principal

    _SCOPE_OF[check] = scope
    return check


# Each scope check made by require_scope, and the scope it requires.
_SCOPE_OF: dict[object, str] = {}


def declared_scopes(dependant: Dependant) -> list[str]:
    """The scopes a route's dependencies require (see ``require_scope``)."""
    return [_SCOPE_OF[d.call] for d in dependant.dependencies if d.call in _SCOPE_OF]


async def refuse_undeclared_scope(request: Request) -> None:
    """Router guard for ``/api/ext``: a route that declares no scope refuses every token."""
    route = request.scope.get("route")
    if not isinstance(route, APIRoute) or not declared_scopes(route.dependant):
        raise ForbiddenError("This route declares no scope")
