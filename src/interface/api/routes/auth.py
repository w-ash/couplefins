from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from structlog.stdlib import get_logger

from src.application.runner import PASSWORDS, execute_use_case
from src.application.use_cases import auth
from src.application.use_cases.auth import CreateToken, LoginCommand
from src.application.use_cases.persons import list_persons
from src.config.settings import AuthConfig, get_settings
from src.domain.entities.person import Person
from src.domain.exceptions import AuthenticationError, RateLimitExceededError
from src.infrastructure.auth.tokens import AccessToken, create_access_token
from src.interface.api.dependencies import CurrentUser
from src.interface.api.known_device import (
    device_for_name,
    device_of,
    remember_device,
)
from src.interface.api.rate_limit import (
    LoginLimiter,
    client_address,
    get_login_limiter,
)
from src.interface.api.schemas.auth import (
    AuthPersonResponse,
    AuthProvidersResponse,
    ChangePasswordRequest,
    LoginRequest,
    ResetPartnerPasswordRequest,
)
from src.interface.api.schemas.persons import PersonResponse

logger = get_logger()

router = APIRouter(prefix="/auth", tags=["auth"])

# One limiter for every check of a person's password: logins, and a signed-in
# person's own password.
type Limiter = Annotated[LoginLimiter, Depends(get_login_limiter)]


def make_token_factory(config: AuthConfig) -> CreateToken:
    def _create(person: Person) -> str:
        return create_access_token(
            AccessToken(person_id=person.id, session_version=person.session_version),
            config.jwt_secret,
            config.token_expiry_minutes,
        )

    return _create


def set_session_cookie(response: Response, token: str, config: AuthConfig) -> None:
    response.set_cookie(
        key=config.cookie_name,
        value=token,
        httponly=True,
        secure=config.cookie_secure,
        samesite=config.cookie_samesite,
        max_age=config.token_expiry_minutes * 60,
        path="/",
    )


def logged_in(
    result: auth.LoginResult,
    response: Response,
    config: AuthConfig,
    device_id: str | None,
) -> None:
    """Set the session cookie, and mark this device known for the person."""
    set_session_cookie(response, result.token, config)
    remember_device(response, result.person, device_id)


@router.get("/persons")
async def list_auth_persons() -> list[AuthPersonResponse]:
    return [
        AuthPersonResponse(name=p.name) for p in await execute_use_case(list_persons)
    ]


@router.get("/providers")
async def list_auth_providers() -> AuthProvidersResponse:
    return AuthProvidersResponse(apple=get_settings().apple.configured)


@router.post("/login")
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    limiter: Limiter,
) -> PersonResponse:
    config = get_settings().auth
    address = client_address(request)
    device_id = await device_for_name(request, body.name)
    try:
        limiter.check(body.name, address, device_id)
        result = await execute_use_case(
            auth.login,
            LoginCommand(name=body.name, password=body.password),
            verify_password=PASSWORDS.verify,
            create_token=make_token_factory(config),
        )
    except (AuthenticationError, RateLimitExceededError) as e:
        logger.warning(
            "login_refused",
            name=body.name,
            address=address,
            known_device=device_id is not None,
            reason=str(e),
        )
        raise
    logged_in(result, response, config, device_id)
    return PersonResponse.from_domain(result.person)


def _end_session(response: Response) -> None:
    response.delete_cookie(key=get_settings().auth.cookie_name, path="/")


@router.post("/logout", status_code=204)
async def logout(response: Response) -> None:
    _end_session(response)


@router.post("/logout-everywhere", status_code=204)
async def logout_everywhere(
    current_user: CurrentUser, request: Request, response: Response
) -> None:
    device_id = device_of(request, current_user)
    person = await execute_use_case(auth.end_sessions, current_user.id)
    _end_session(response)
    # A device already known from a login stays known, so its owner can log back
    # in on it during an attack. A session alone never makes a device known.
    if device_id is not None:
        remember_device(response, person, device_id)


@router.get("/me")
async def get_me(
    current_user: CurrentUser,
) -> PersonResponse:
    return PersonResponse.from_domain(current_user)


@router.post("/change-password", status_code=204)
async def change_password(
    body: ChangePasswordRequest,
    current_user: CurrentUser,
    request: Request,
    response: Response,
    limiter: Limiter,
) -> None:
    device_id = device_of(request, current_user)
    limiter.check(current_user.name, client_address(request), device_id)
    config = get_settings().auth
    result = await execute_use_case(
        auth.change_password,
        current_user.id,
        body.current_password,
        body.new_password,
        passwords=PASSWORDS,
        create_token=make_token_factory(config),
    )
    logged_in(result, response, config, device_id)


@router.post("/reset-partner-password", status_code=204)
async def reset_partner_password(
    body: ResetPartnerPasswordRequest,
    current_user: CurrentUser,
    request: Request,
    limiter: Limiter,
) -> None:
    limiter.check(
        current_user.name, client_address(request), device_of(request, current_user)
    )
    await execute_use_case(
        auth.reset_partner_password,
        current_user.id,
        body.current_password,
        body.new_password,
        passwords=PASSWORDS,
    )
