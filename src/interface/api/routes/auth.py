from collections.abc import Callable
from uuid import UUID

from fastapi import APIRouter, Response

from src.application.runner import execute_use_case
from src.application.use_cases import auth
from src.application.use_cases.auth import LoginCommand, SetInitialPasswordCommand
from src.application.use_cases.persons import list_persons
from src.config.settings import AuthConfig, get_settings
from src.infrastructure.auth.password import hash_password, verify_password
from src.infrastructure.auth.tokens import create_access_token
from src.interface.api.dependencies import CurrentUser
from src.interface.api.schemas.auth import (
    AuthPersonResponse,
    AuthProvidersResponse,
    ChangePasswordRequest,
    LoginRequest,
    ResetPartnerPasswordRequest,
    SetInitialPasswordRequest,
)
from src.interface.api.schemas.persons import PersonResponse

router = APIRouter(prefix="/auth", tags=["auth"])


def make_token_factory(config: AuthConfig) -> Callable[[UUID], str]:
    def _create(person_id: UUID) -> str:
        return create_access_token(
            person_id, config.jwt_secret, config.token_expiry_minutes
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


def _logged_in(
    result: auth.LoginResult, response: Response, config: AuthConfig
) -> PersonResponse:
    """Set the session cookie and answer the person."""
    set_session_cookie(response, result.token, config)
    return PersonResponse.from_domain(result.person)


@router.get("/persons")
async def list_auth_persons() -> list[AuthPersonResponse]:
    return [
        AuthPersonResponse(name=p.name, has_password=bool(p.password_hash))
        for p in await execute_use_case(list_persons)
    ]


@router.get("/providers")
async def list_auth_providers() -> AuthProvidersResponse:
    return AuthProvidersResponse(apple=get_settings().apple.configured)


@router.post("/login")
async def login(body: LoginRequest, response: Response) -> PersonResponse:
    config = get_settings().auth
    result = await execute_use_case(
        auth.login,
        LoginCommand(name=body.name, password=body.password),
        verify_password=verify_password,
        create_token=make_token_factory(config),
    )
    return _logged_in(result, response, config)


@router.post("/logout", status_code=204)
async def logout(response: Response) -> None:
    response.delete_cookie(key=get_settings().auth.cookie_name, path="/")


@router.post("/set-initial-password")
async def set_initial_password(
    body: SetInitialPasswordRequest, response: Response
) -> PersonResponse:
    config = get_settings().auth
    result = await execute_use_case(
        auth.set_initial_password,
        SetInitialPasswordCommand(name=body.name, new_password=body.new_password),
        hash_password=hash_password,
        create_token=make_token_factory(config),
    )
    return _logged_in(result, response, config)


@router.get("/me")
async def get_me(
    current_user: CurrentUser,
) -> PersonResponse:
    return PersonResponse.from_domain(current_user)


@router.post("/change-password", status_code=204)
async def change_password(
    body: ChangePasswordRequest,
    current_user: CurrentUser,
) -> None:
    await execute_use_case(
        auth.change_password,
        current_user.id,
        body.current_password,
        body.new_password,
        verify_password=verify_password,
        hash_password=hash_password,
    )


@router.post("/reset-partner-password", status_code=204)
async def reset_partner_password(
    body: ResetPartnerPasswordRequest,
    current_user: CurrentUser,
) -> None:
    await execute_use_case(
        auth.reset_partner_password,
        current_user.id,
        body.new_password,
        hash_password=hash_password,
    )
