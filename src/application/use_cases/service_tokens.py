"""Service tokens: create, rotate, revoke, list, and resolve a bearer to its principal.

Either owner manages every token, from the Settings page or, for first setup and
recovery, the CLI (``actor_id`` None). A secret is returned once, by create and rotate,
and never stored. Nothing is cached beyond a request, so a revoked token is refused on
the very next one. A use moves ``last_used_at``; a refused use of a known token
(expired, revoked, or rotated away) is counted against it, so the Settings list shows
the failed uses.
"""

from collections.abc import Callable
from datetime import UTC, date, datetime
from uuid import UUID, uuid4

from attrs import define, evolve

from src.application.use_cases._shared.entity_lookup import require_by_id
from src.application.use_cases._shared.household_clock import household_time
from src.domain.entities.service_token import ServiceToken
from src.domain.exceptions import AuthenticationError, DuplicateError, ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.service_tokens import (
    DEFAULT_OVERLAP,
    MAX_LIFETIME,
    check_name,
    expiry,
    role_scopes,
    role_spec,
    token_hash,
    well_formed,
)

type SecretMaker = Callable[[], str]


@define(frozen=True, slots=True)
class IssuedToken:
    """A token as created or rotated: the record, and the secret shown once."""

    token: ServiceToken
    secret: str


@define(frozen=True, slots=True)
class ServicePrincipal:
    """Who a request with a service token acts as."""

    token_id: UUID
    name: str
    role: str
    for_person_id: UUID | None
    expires_at: datetime
    expiring_soon: bool

    @property
    def scopes(self) -> tuple[str, ...]:
        return role_scopes(self.role)


@define(frozen=True, slots=True)
class CreateTokenCommand:
    name: str
    role: str
    expires: str | date | None
    note: str
    for_person_id: UUID | None
    actor_id: UUID | None


@define(frozen=True, slots=True)
class _TokenDraft:
    """What a new token is, before it has a secret."""

    name: str
    role: str
    for_person_id: UUID | None
    note: str
    expires_at: datetime
    rotated_from_id: UUID | None = None


def _issue(
    secret: str, draft: _TokenDraft, actor_id: UUID | None, now: datetime
) -> IssuedToken:
    token = ServiceToken(
        id=uuid4(),
        name=draft.name,
        role=draft.role,
        for_person_id=draft.for_person_id,
        token_hash=token_hash(secret),
        last_four=secret[-4:],
        note=draft.note.strip(),
        created_at=now,
        created_by_person_id=actor_id,
        expires_at=draft.expires_at,
        last_used_at=None,
        last_used_route=None,
        rotated_from_id=draft.rotated_from_id,
        overlap_ends_at=None,
        revoked_at=None,
        revoked_by_person_id=None,
        failed_uses=0,
        last_failed_at=None,
        last_failed_reason=None,
    )
    return IssuedToken(token=token, secret=secret)


async def create_token(
    uow: UnitOfWorkProtocol,
    command: CreateTokenCommand,
    *,
    new_secret: SecretMaker,
    now: datetime | None = None,
) -> IssuedToken:
    """Create a token and return its secret once.

    The token holds its role's scopes, as every token does. Raise ValidationError for a bad name, role,
    or expiry, or an agent role with no person; DuplicateError when a current token
    has the name.
    """
    now = now or datetime.now(UTC)
    name = check_name(command.name)
    spec = role_spec(command.role)
    if spec.for_person and command.for_person_id is None:
        raise ValidationError(f"A {spec.name} token acts for one person: name them")
    if not spec.for_person and command.for_person_id is not None:
        raise ValidationError(f"A {spec.name} token acts for no person")
    if command.for_person_id is not None:
        await require_by_id(uow.persons.get_by_id, command.for_person_id, "Person")
    if await uow.service_tokens.get_current_by_name(name):
        raise DuplicateError(f"A token named {name} exists; rotate or revoke it")
    draft = _TokenDraft(
        name=name,
        role=command.role,
        for_person_id=command.for_person_id,
        note=command.note,
        expires_at=expiry(command.expires, household_time(now)),
    )
    issued = _issue(new_secret(), draft, command.actor_id, now)
    await uow.service_tokens.save(issued.token)
    await uow.commit()
    return issued


async def rotate_token(
    uow: UnitOfWorkProtocol,
    token_id: UUID,
    expires: str | date | None,
    actor_id: UUID | None,
    *,
    new_secret: SecretMaker,
) -> IssuedToken:
    """Make a successor with the same name and role, and return its secret once.

    The successor keeps the old token's lifetime unless a new expiry is given. The old token works until its overlap
    ends (7 days). Raise ValidationError for a revoked token, one already rotated,
    or one whose role no longer exists.
    """
    now = datetime.now(UTC)
    old = await require_by_id(uow.service_tokens.get_by_id, token_id, "Token")
    if old.revoked_at is not None:
        raise ValidationError("A revoked token cannot be rotated")
    if old.overlap_ends_at is not None:
        raise ValidationError("This token was already rotated")
    role_spec(old.role)
    expires_at = (
        expiry(expires, household_time(now))
        if expires is not None
        else now + min(old.expires_at - old.created_at, MAX_LIFETIME)
    )
    overlap_end = min(now + DEFAULT_OVERLAP, old.expires_at)
    await uow.service_tokens.save(evolve(old, overlap_ends_at=overlap_end))
    draft = _TokenDraft(
        name=old.name,
        role=old.role,
        for_person_id=old.for_person_id,
        note=old.note,
        expires_at=expires_at,
        rotated_from_id=old.id,
    )
    issued = _issue(new_secret(), draft, actor_id, now)
    await uow.service_tokens.save(issued.token)
    await uow.commit()
    return issued


async def revoke_token(
    uow: UnitOfWorkProtocol, token_id: UUID, actor_id: UUID | None
) -> ServiceToken:
    """Revoke a token. It is refused from the next request on."""
    token = await require_by_id(uow.service_tokens.get_by_id, token_id, "Token")
    if token.revoked_at is not None:
        return token
    saved = await uow.service_tokens.save(
        evolve(token, revoked_at=datetime.now(UTC), revoked_by_person_id=actor_id)
    )
    await uow.commit()
    return saved


async def end_overlap(uow: UnitOfWorkProtocol, token_id: UUID) -> ServiceToken:
    """End a rotated token's overlap now, so only its successor works."""
    token = await require_by_id(uow.service_tokens.get_by_id, token_id, "Token")
    if token.overlap_ends_at is None:
        raise ValidationError("This token has not been rotated")
    now = datetime.now(UTC)
    if token.overlap_ends_at <= now:
        return token
    saved = await uow.service_tokens.save(evolve(token, overlap_ends_at=now))
    await uow.commit()
    return saved


async def list_tokens(uow: UnitOfWorkProtocol) -> list[ServiceToken]:
    """Every token, newest first, whoever made it and whatever its state."""
    return await uow.service_tokens.list_all()


async def find_current_by_name(uow: UnitOfWorkProtocol, name: str) -> ServiceToken:
    """The current token with this name, for the CLI."""
    found = await uow.service_tokens.get_current_by_name(name)
    if not found:
        raise ValidationError(f"No current token named {name}")
    return found[0]


async def authenticate_token(
    uow: UnitOfWorkProtocol, secret: str, route: str
) -> ServicePrincipal:
    """Return the principal, or raise AuthenticationError naming why not.

    A malformed token or a bad checksum is refused before any database read.
    """
    if not well_formed(secret):
        raise AuthenticationError("Malformed token")
    now = datetime.now(UTC)
    token = await uow.service_tokens.get_by_hash(token_hash(secret))
    if token is None:
        raise AuthenticationError("Unknown token")
    state = token.state(now)
    if not token.works(now):
        await uow.service_tokens.save(token.failed(now, state))
        await uow.commit()
        raise AuthenticationError(f"Token {state}")
    await uow.service_tokens.save(token.used(now, route))
    await uow.commit()
    return ServicePrincipal(
        token_id=token.id,
        name=token.name,
        role=token.role,
        for_person_id=token.for_person_id,
        expires_at=token.expires_at,
        expiring_soon=token.expiring_soon(now),
    )
