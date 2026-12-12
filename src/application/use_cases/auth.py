"""Sign-in: passwords, Apple IDs, and the session token a login returns."""

from collections.abc import Awaitable, Callable
from uuid import UUID

from attrs import define, evolve, field

from src.application.use_cases._shared.entity_lookup import require_by_id
from src.domain.auth import validate_password_strength
from src.domain.entities.person import Person
from src.domain.exceptions import (
    AuthenticationError,
    DuplicateError,
    IncorrectPasswordError,
    NotFoundError,
)
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.validators import not_blank

type VerifyPassword = Callable[[str, str], Awaitable[bool]]
type HashPassword = Callable[[str], Awaitable[str]]


@define(frozen=True, slots=True)
class Passwords:
    """How passwords are checked and hashed."""

    verify: VerifyPassword
    hash: HashPassword


# Signs a session token for a person at their current session number.
type CreateToken = Callable[[Person], str]

_AUTH_FAILURE = "Invalid name or password"


@define(frozen=True, slots=True)
class LoginCommand:
    name: str = field(validator=not_blank)
    password: str = field(validator=not_blank)


@define(frozen=True, slots=True)
class LoginResult:
    person: Person
    token: str


async def login(
    uow: UnitOfWorkProtocol,
    command: LoginCommand,
    *,
    verify_password: VerifyPassword,
    create_token: CreateToken,
) -> LoginResult:
    """Log in by name and password."""
    person = await uow.persons.get_by_name(command.name)
    if person is None or not person.password_hash:
        raise AuthenticationError(_AUTH_FAILURE)
    if not await verify_password(command.password, person.password_hash):
        raise AuthenticationError(_AUTH_FAILURE)
    return LoginResult(person=person, token=create_token(person))


async def apple_login(
    uow: UnitOfWorkProtocol, apple_sub: str, *, create_token: CreateToken
) -> LoginResult:
    """Log in the person whose linked Apple ID has this `sub`. An Apple ID that
    no person has linked never creates or matches a person."""
    person = await uow.persons.get_by_apple_sub(apple_sub)
    if person is None:
        raise AuthenticationError("This Apple ID is not linked to anyone")
    return LoginResult(person=person, token=create_token(person))


async def link_apple_id(
    uow: UnitOfWorkProtocol, person_id: UUID, apple_sub: str | None
) -> Person:
    """Link an Apple ID to a person, or unlink it when `apple_sub` is None."""
    person = await require_by_id(uow.persons.get_by_id, person_id, "Person")
    if apple_sub is not None:
        holder = await uow.persons.get_by_apple_sub(apple_sub)
        if holder is not None and holder.id != person.id:
            raise DuplicateError("This Apple ID is linked to someone else")
    updated = await uow.persons.save(evolve(person, apple_sub=apple_sub))
    await uow.commit()
    return updated


async def _require_own_password(
    person: Person, password: str, passwords: Passwords
) -> None:
    if not person.password_hash or not await passwords.verify(
        password, person.password_hash
    ):
        raise IncorrectPasswordError("Your current password is incorrect")


def _with_new_password(person: Person, password_hash: str) -> Person:
    """The person with a new password, and every earlier session ended."""
    return evolve(
        person,
        password_hash=password_hash,
        session_version=person.session_version + 1,
    )


def _reset(person: Person, password_hash: str) -> Person:
    """A password set by someone else: also unlink the Apple ID, since a reset
    usually follows lost access, and whoever had it may have linked their own."""
    return evolve(_with_new_password(person, password_hash), apple_sub=None)


async def confirm_password(
    uow: UnitOfWorkProtocol, person_id: UUID, password: str, *, passwords: Passwords
) -> None:
    """Check a signed-in person's own password before a change to how they sign in."""
    person = await require_by_id(uow.persons.get_by_id, person_id, "Person")
    await _require_own_password(person, password, passwords)


async def change_password(
    uow: UnitOfWorkProtocol,
    person_id: UUID,
    current_password: str,
    new_password: str,
    *,
    passwords: Passwords,
    create_token: CreateToken,
) -> LoginResult:
    """Change a person's password after a check of the current one. End their
    other sessions, and return the person with a new token for this one."""
    person = await require_by_id(uow.persons.lock, person_id, "Person")
    await _require_own_password(person, current_password, passwords)
    validate_password_strength(new_password)
    updated = _with_new_password(person, await passwords.hash(new_password))
    await uow.persons.save(updated)
    await uow.commit()
    return LoginResult(person=updated, token=create_token(updated))


async def reset_partner_password(
    uow: UnitOfWorkProtocol,
    requester_person_id: UUID,
    requester_password: str,
    new_password: str,
    *,
    passwords: Passwords,
) -> None:
    """Set the partner's password after a check of the requester's own, end
    every session the partner has, and unlink their Apple ID."""
    people = await uow.persons.get_all()
    requester = next((p for p in people if p.id == requester_person_id), None)
    partner_id = next((p.id for p in people if p.id != requester_person_id), None)
    partner = await uow.persons.lock(partner_id) if partner_id else None
    if requester is None or partner is None:
        raise NotFoundError("Partner not found")
    await _require_own_password(requester, requester_password, passwords)
    validate_password_strength(new_password)
    await uow.persons.save(_reset(partner, await passwords.hash(new_password)))
    await uow.commit()


async def holds_session_number(
    uow: UnitOfWorkProtocol, name: str, person_id: UUID, session_version: int
) -> bool:
    """Whether the person named ``name`` is ``person_id`` at ``session_version``:
    a known-device token for them, issued since their sessions last ended."""
    person = await uow.persons.get_by_name(name)
    return (
        person is not None
        and person.id == person_id
        and person.session_version == session_version
    )


async def end_sessions(uow: UnitOfWorkProtocol, person_id: UUID) -> Person:
    """End every session a person has, and forget every device as known. Return
    the person at their new session number."""
    person = await require_by_id(uow.persons.lock, person_id, "Person")
    updated = evolve(person, session_version=person.session_version + 1)
    await uow.persons.save(updated)
    await uow.commit()
    return updated


async def set_password(
    uow: UnitOfWorkProtocol, name: str, new_password: str, *, passwords: Passwords
) -> Person:
    """Set a person's password with no check of the old one, for an operator at
    the command line, end every session the person has, and unlink their Apple ID."""
    found = await uow.persons.get_by_name(name)
    person = await uow.persons.lock(found.id) if found else None
    if person is None:
        raise NotFoundError(f"No person named {name}")
    validate_password_strength(new_password)
    updated = _reset(person, await passwords.hash(new_password))
    await uow.persons.save(updated)
    await uow.commit()
    return updated
