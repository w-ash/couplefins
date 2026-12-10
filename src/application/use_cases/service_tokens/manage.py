"""Create, rotate, revoke, and list service tokens.

Either owner manages every token, from the Settings page or, for first setup and
recovery, the CLI (``actor_id`` None). A secret is returned once, by create and rotate,
and never stored.
"""

from collections.abc import Callable
from datetime import UTC, date, datetime
from uuid import UUID, uuid4

from attrs import define, evolve

from src.application.use_cases._shared.entity_lookup import require_by_id
from src.domain.entities.service_token import ServiceToken
from src.domain.exceptions import DuplicateError, ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.service_tokens import (
    DEFAULT_OVERLAP,
    MAX_LIFETIME,
    check_name,
    check_scopes,
    expiry,
    role_spec,
    token_hash,
)

type Clock = Callable[[], datetime]
type SecretMaker = Callable[[], str]


def utc_now() -> datetime:
    return datetime.now(UTC)


@define(frozen=True, slots=True)
class IssuedToken:
    """A token as created or rotated: the record, and the secret shown once."""

    token: ServiceToken
    secret: str


@define(frozen=True, slots=True)
class TokenDraft:
    """What a new token is, before it has a secret."""

    name: str
    role: str
    scopes: tuple[str, ...]
    for_person_id: UUID | None
    note: str
    expires_at: datetime
    rotated_from_id: UUID | None = None


def _issue(
    secret: str, draft: TokenDraft, actor_id: UUID | None, now: datetime
) -> IssuedToken:
    token = ServiceToken(
        id=uuid4(),
        name=draft.name,
        role=draft.role,
        scopes=draft.scopes,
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


@define(frozen=True, slots=True)
class CreateTokenCommand:
    name: str
    role: str
    scopes: tuple[str, ...] | None
    expires: str | date | None
    note: str
    for_person_id: UUID | None
    actor_id: UUID | None


@define(slots=True)
class CreateTokenUseCase:
    new_secret: SecretMaker
    clock: Clock = utc_now

    async def execute(
        self, command: CreateTokenCommand, uow: UnitOfWorkProtocol
    ) -> IssuedToken:
        """Create a token and return its secret once.

        Raise ValidationError for a bad name, role, scope, or expiry, or an agent role
        with no person; DuplicateError when a current token has the name.
        """
        now = self.clock()
        name = check_name(command.name)
        spec = role_spec(command.role)
        scopes = check_scopes(command.role, command.scopes)
        if spec.for_person and command.for_person_id is None:
            raise ValidationError(f"A {spec.name} token acts for one person: name them")
        if not spec.for_person and command.for_person_id is not None:
            raise ValidationError(f"A {spec.name} token acts for no person")
        async with uow:
            if command.for_person_id is not None:
                await require_by_id(
                    uow.persons.get_by_id, command.for_person_id, "Person"
                )
            if await uow.service_tokens.get_current_by_name(name):
                raise DuplicateError(
                    f"A token named {name} exists; rotate or revoke it"
                )
            draft = TokenDraft(
                name=name,
                role=command.role,
                scopes=scopes,
                for_person_id=command.for_person_id,
                note=command.note,
                expires_at=expiry(command.expires, now),
            )
            issued = _issue(self.new_secret(), draft, command.actor_id, now)
            await uow.service_tokens.save(issued.token)
            await uow.commit()
            return issued


@define(frozen=True, slots=True)
class RotateTokenCommand:
    token_id: UUID
    scopes: tuple[str, ...] | None
    expires: str | date | None
    actor_id: UUID | None


@define(slots=True)
class RotateTokenUseCase:
    new_secret: SecretMaker
    clock: Clock = utc_now

    async def execute(
        self, command: RotateTokenCommand, uow: UnitOfWorkProtocol
    ) -> IssuedToken:
        """Make a successor with the same name and role, and return its secret once.

        The successor keeps the scopes unless new ones are given, and the old token's
        lifetime unless a new expiry is given. The old token works until its overlap
        ends (7 days). Raise ValidationError for a revoked token or one already rotated.
        """
        now = self.clock()
        async with uow:
            old = await require_by_id(
                uow.service_tokens.get_by_id, command.token_id, "Token"
            )
            if old.revoked_at is not None:
                raise ValidationError("A revoked token cannot be rotated")
            if old.overlap_ends_at is not None:
                raise ValidationError("This token was already rotated")
            scopes = (
                check_scopes(old.role, command.scopes)
                if command.scopes is not None
                else old.scopes
            )
            expires_at = (
                expiry(command.expires, now)
                if command.expires is not None
                else now + min(old.expires_at - old.created_at, MAX_LIFETIME)
            )
            overlap_end = min(now + DEFAULT_OVERLAP, old.expires_at)
            await uow.service_tokens.save(evolve(old, overlap_ends_at=overlap_end))
            draft = TokenDraft(
                name=old.name,
                role=old.role,
                scopes=scopes,
                for_person_id=old.for_person_id,
                note=old.note,
                expires_at=expires_at,
                rotated_from_id=old.id,
            )
            issued = _issue(self.new_secret(), draft, command.actor_id, now)
            await uow.service_tokens.save(issued.token)
            await uow.commit()
            return issued


@define(frozen=True, slots=True)
class TokenActionCommand:
    token_id: UUID
    actor_id: UUID | None


@define(slots=True)
class RevokeTokenUseCase:
    clock: Clock = utc_now

    async def execute(
        self, command: TokenActionCommand, uow: UnitOfWorkProtocol
    ) -> ServiceToken:
        """Revoke a token. It is refused from the next request on."""
        async with uow:
            token = await require_by_id(
                uow.service_tokens.get_by_id, command.token_id, "Token"
            )
            if token.revoked_at is not None:
                return token
            saved = await uow.service_tokens.save(
                evolve(
                    token,
                    revoked_at=self.clock(),
                    revoked_by_person_id=command.actor_id,
                )
            )
            await uow.commit()
            return saved


@define(slots=True)
class EndOverlapUseCase:
    clock: Clock = utc_now

    async def execute(
        self, command: TokenActionCommand, uow: UnitOfWorkProtocol
    ) -> ServiceToken:
        """End a rotated token's overlap now, so only its successor works."""
        async with uow:
            token = await require_by_id(
                uow.service_tokens.get_by_id, command.token_id, "Token"
            )
            if token.overlap_ends_at is None:
                raise ValidationError("This token has not been rotated")
            now = self.clock()
            if token.overlap_ends_at <= now:
                return token
            saved = await uow.service_tokens.save(evolve(token, overlap_ends_at=now))
            await uow.commit()
            return saved


async def list_tokens(uow: UnitOfWorkProtocol) -> list[ServiceToken]:
    """Every token, newest first, whoever made it and whatever its state."""
    async with uow:
        return await uow.service_tokens.list_all()


async def find_current_by_name(uow: UnitOfWorkProtocol, name: str) -> ServiceToken:
    """The current token with this name, for the CLI."""
    async with uow:
        found = await uow.service_tokens.get_current_by_name(name)
        if not found:
            raise ValidationError(f"No current token named {name}")
        return found[0]
