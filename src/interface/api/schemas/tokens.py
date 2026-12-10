from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from src.application.use_cases.service_tokens.manage import IssuedToken
from src.domain.entities.service_token import ServiceToken, TokenState
from src.domain.service_tokens import RoleSpec, expiring_soon, is_long_lived

type ExpiryChoice = Literal["7d", "30d", "90d", "365d"]


class TokenResponse(BaseModel):
    """A token as the Settings list shows it. The secret is never here."""

    id: UUID
    name: str
    role: str
    scopes: list[str]
    for_person_id: UUID | None
    note: str
    last_four: str
    created_at: datetime
    created_by_person_id: UUID | None
    expires_at: datetime
    long_lived: bool
    state: TokenState
    expiring_soon: bool
    last_used_at: datetime | None
    last_used_route: str | None
    rotated_from_id: UUID | None
    overlap_ends_at: datetime | None
    revoked_at: datetime | None
    revoked_by_person_id: UUID | None
    failed_uses: int
    last_failed_at: datetime | None
    last_failed_reason: str | None

    @classmethod
    def from_domain(cls, t: ServiceToken, now: datetime) -> TokenResponse:
        state = t.state(now)
        return cls(
            id=t.id,
            name=t.name,
            role=t.role,
            scopes=list(t.scopes),
            for_person_id=t.for_person_id,
            note=t.note,
            last_four=t.last_four,
            created_at=t.created_at,
            created_by_person_id=t.created_by_person_id,
            expires_at=t.expires_at,
            long_lived=is_long_lived(t.created_at, t.expires_at),
            state=state,
            expiring_soon=state == "live"
            and expiring_soon(t.expires_at, now, t.created_at),
            last_used_at=t.last_used_at,
            last_used_route=t.last_used_route,
            rotated_from_id=t.rotated_from_id,
            overlap_ends_at=t.overlap_ends_at,
            revoked_at=t.revoked_at,
            revoked_by_person_id=t.revoked_by_person_id,
            failed_uses=t.failed_uses,
            last_failed_at=t.last_failed_at,
            last_failed_reason=t.last_failed_reason,
        )


class IssuedTokenResponse(BaseModel):
    """A created or rotated token. ``secret`` is shown once and cannot be read again."""

    token: TokenResponse
    secret: str

    @classmethod
    def from_issued(cls, issued: IssuedToken, now: datetime) -> IssuedTokenResponse:
        return cls(
            token=TokenResponse.from_domain(issued.token, now), secret=issued.secret
        )


class CreateTokenRequest(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    role: str = Field(min_length=1, max_length=80)
    # None: the role's preselected scopes.
    scopes: list[str] | None = None
    # A choice or a date; None: 90 days.
    expires: ExpiryChoice | date | None = None
    # Where the token will be kept, for whoever rotates it next.
    note: str = Field(default="", max_length=500)
    for_person_id: UUID | None = None


class RotateTokenRequest(BaseModel):
    scopes: list[str] | None = None
    expires: ExpiryChoice | date | None = None


class RoleResponse(BaseModel):
    name: str
    description: str
    allowed: list[str]
    preselected: list[str]
    for_person: bool
    # A named role is sent as "<role>:<name>", e.g. agent:checker.
    named: bool

    @classmethod
    def from_domain(cls, spec: RoleSpec) -> RoleResponse:
        return cls(
            name=spec.name,
            description=spec.description,
            allowed=list(spec.allowed),
            preselected=list(spec.preselected),
            for_person=spec.for_person,
            named=spec.named,
        )
