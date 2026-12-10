"""``/api/v1/tokens``: both owners see and manage every service token (session cookie)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from src.application.runner import execute_use_case
from src.application.use_cases.service_tokens.manage import (
    CreateTokenCommand,
    CreateTokenUseCase,
    EndOverlapUseCase,
    RevokeTokenUseCase,
    RotateTokenCommand,
    RotateTokenUseCase,
    TokenActionCommand,
    list_tokens,
    utc_now,
)
from src.domain.entities.person import Person
from src.domain.service_tokens import ROLES
from src.infrastructure.auth.service_token_secrets import new_service_token
from src.infrastructure.events.event_bus import event_bus
from src.interface.api.dependencies import get_current_user
from src.interface.api.schemas.tokens import (
    CreateTokenRequest,
    IssuedTokenResponse,
    RoleResponse,
    RotateTokenRequest,
    TokenResponse,
)

router = APIRouter(tags=["tokens"])
type CurrentUser = Annotated[Person, Depends(get_current_user)]


@router.get("/tokens")
async def get_tokens(_user: CurrentUser) -> list[TokenResponse]:
    now = utc_now()
    tokens = await execute_use_case(list_tokens)
    return [TokenResponse.from_domain(t, now) for t in tokens]


@router.get("/tokens/warnings")
async def get_token_warnings(_user: CurrentUser) -> list[TokenResponse]:
    """Tokens within 14 days of expiry, for the banner on every page."""
    tokens = await get_tokens(_user)
    return [t for t in tokens if t.expiring_soon]


@router.get("/tokens/roles")
async def get_token_roles(_user: CurrentUser) -> list[RoleResponse]:
    return [RoleResponse.from_domain(spec) for spec in ROLES.values()]


@router.post("/tokens", status_code=201)
async def create_token(
    body: CreateTokenRequest, user: CurrentUser
) -> IssuedTokenResponse:
    command = CreateTokenCommand(
        name=body.name,
        role=body.role,
        scopes=tuple(body.scopes) if body.scopes is not None else None,
        expires=body.expires,
        note=body.note,
        for_person_id=body.for_person_id,
        actor_id=user.id,
    )
    issued = await execute_use_case(
        lambda uow: CreateTokenUseCase(new_secret=new_service_token).execute(
            command, uow
        )
    )
    event_bus.broadcast("tokens")
    return IssuedTokenResponse.from_issued(issued, utc_now())


@router.post("/tokens/{token_id}/rotate", status_code=201)
async def rotate_token(
    token_id: UUID, body: RotateTokenRequest, user: CurrentUser
) -> IssuedTokenResponse:
    command = RotateTokenCommand(
        token_id=token_id,
        scopes=tuple(body.scopes) if body.scopes is not None else None,
        expires=body.expires,
        actor_id=user.id,
    )
    issued = await execute_use_case(
        lambda uow: RotateTokenUseCase(new_secret=new_service_token).execute(
            command, uow
        )
    )
    event_bus.broadcast("tokens")
    return IssuedTokenResponse.from_issued(issued, utc_now())


@router.post("/tokens/{token_id}/revoke")
async def revoke_token(token_id: UUID, user: CurrentUser) -> TokenResponse:
    command = TokenActionCommand(token_id=token_id, actor_id=user.id)
    token = await execute_use_case(
        lambda uow: RevokeTokenUseCase().execute(command, uow)
    )
    event_bus.broadcast("tokens")
    return TokenResponse.from_domain(token, utc_now())


@router.post("/tokens/{token_id}/end-overlap")
async def end_token_overlap(token_id: UUID, user: CurrentUser) -> TokenResponse:
    command = TokenActionCommand(token_id=token_id, actor_id=user.id)
    token = await execute_use_case(
        lambda uow: EndOverlapUseCase().execute(command, uow)
    )
    event_bus.broadcast("tokens")
    return TokenResponse.from_domain(token, utc_now())
