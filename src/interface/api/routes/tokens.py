"""``/api/v1/tokens``: both owners see and manage every service token (session cookie)."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Request

from src.application.runner import execute_use_case
from src.application.use_cases import service_tokens
from src.domain.entities.service_token import ServiceToken
from src.domain.service_tokens import ROLES
from src.infrastructure.auth.service_token_secrets import new_service_token
from src.infrastructure.events.event_bus import event_bus
from src.interface.api.dependencies import CurrentUser
from src.interface.api.own_password import confirm_own_password
from src.interface.api.schemas.tokens import (
    CreateTokenRequest,
    IssuedTokenResponse,
    RoleResponse,
    RotateTokenRequest,
    TokenResponse,
)

router = APIRouter(tags=["tokens"])


@router.get("/tokens")
async def get_tokens(_user: CurrentUser) -> list[TokenResponse]:
    now = datetime.now(UTC)
    tokens = await execute_use_case(service_tokens.list_tokens)
    return [TokenResponse.from_domain(t, now) for t in tokens]


@router.get("/tokens/warnings")
async def get_token_warnings(_user: CurrentUser) -> list[TokenResponse]:
    """Tokens within 14 days of expiry, for the banner on every page."""
    now = datetime.now(UTC)
    tokens = await execute_use_case(service_tokens.list_tokens)
    return [TokenResponse.from_domain(t, now) for t in tokens if t.expiring_soon(now)]


@router.get("/tokens/roles")
async def get_token_roles(_user: CurrentUser) -> list[RoleResponse]:
    return [RoleResponse.model_validate(spec) for spec in ROLES.values()]


@router.post("/tokens", status_code=201)
async def create_token(
    body: CreateTokenRequest, user: CurrentUser, request: Request
) -> IssuedTokenResponse:
    # A token lets an agent or a job act for the household, so making one takes
    # the person's password, not only their session.
    await confirm_own_password(request, user, body.current_password)
    command = service_tokens.CreateTokenCommand(
        name=body.name,
        role=body.role,
        expires=body.expires,
        note=body.note,
        for_person_id=body.for_person_id,
        actor_id=user.id,
    )
    issued = await execute_use_case(
        service_tokens.create_token, command, new_secret=new_service_token
    )
    event_bus.broadcast("tokens")
    return IssuedTokenResponse.from_issued(issued, datetime.now(UTC))


@router.post("/tokens/{token_id}/rotate", status_code=201)
async def rotate_token(
    token_id: UUID, body: RotateTokenRequest, user: CurrentUser, request: Request
) -> IssuedTokenResponse:
    await confirm_own_password(request, user, body.current_password)
    issued = await execute_use_case(
        service_tokens.rotate_token,
        token_id,
        body.expires,
        user.id,
        new_secret=new_service_token,
    )
    event_bus.broadcast("tokens")
    return IssuedTokenResponse.from_issued(issued, datetime.now(UTC))


def _changed(token: ServiceToken) -> TokenResponse:
    """Announce the change and show the token as it now is."""
    event_bus.broadcast("tokens")
    return TokenResponse.from_domain(token, datetime.now(UTC))


@router.post("/tokens/{token_id}/revoke")
async def revoke_token(token_id: UUID, user: CurrentUser) -> TokenResponse:
    return _changed(
        await execute_use_case(service_tokens.revoke_token, token_id, user.id)
    )


@router.post("/tokens/{token_id}/end-overlap")
async def end_token_overlap(token_id: UUID, _user: CurrentUser) -> TokenResponse:
    return _changed(await execute_use_case(service_tokens.end_overlap, token_id))
