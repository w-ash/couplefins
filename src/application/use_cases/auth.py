"""Sign-in: passwords, Apple IDs, and the session token a login returns."""

from collections.abc import Callable
from uuid import UUID

from attrs import define, evolve, field

from src.application.use_cases._shared.command_validators import non_empty
from src.application.use_cases._shared.entity_lookup import require_by_id
from src.domain.auth import validate_password_strength
from src.domain.entities.person import Person
from src.domain.exceptions import (
    AuthenticationError,
    DuplicateError,
    NotFoundError,
    ValidationError,
)
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol

_AUTH_FAILURE = "Invalid name or password"


@define(frozen=True, slots=True)
class LoginCommand:
    name: str = field(validator=non_empty)
    password: str = field(validator=non_empty)


@define(frozen=True, slots=True)
class SetInitialPasswordCommand:
    name: str = field(validator=non_empty)
    new_password: str = field(validator=non_empty)


@define(frozen=True, slots=True)
class LoginResult:
    person: Person
    token: str


async def login(
    uow: UnitOfWorkProtocol,
    command: LoginCommand,
    *,
    verify_password: Callable[[str, str], bool],
    create_token: Callable[[UUID], str],
) -> LoginResult:
    """Log in by name and password."""
    person = await uow.persons.get_by_name(command.name)
    if person is None or not person.password_hash:
        raise AuthenticationError(_AUTH_FAILURE)
    if not verify_password(command.password, person.password_hash):
        raise AuthenticationError(_AUTH_FAILURE)
    return LoginResult(person=person, token=create_token(person.id))


async def apple_login(
    uow: UnitOfWorkProtocol, apple_sub: str, *, create_token: Callable[[UUID], str]
) -> LoginResult:
    """Log in the person whose linked Apple ID has this `sub`. An Apple ID that
    no person has linked never creates or matches a person."""
    person = await uow.persons.get_by_apple_sub(apple_sub)
    if person is None:
        raise AuthenticationError("This Apple ID is not linked to anyone")
    return LoginResult(person=person, token=create_token(person.id))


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


async def set_initial_password(
    uow: UnitOfWorkProtocol,
    command: SetInitialPasswordCommand,
    *,
    hash_password: Callable[[str], str],
    create_token: Callable[[UUID], str],
) -> LoginResult:
    """Set the first password of a person who has none, and log them in."""
    person = await uow.persons.get_by_name(command.name)
    if person is None:
        raise AuthenticationError("Person not found")
    if person.password_hash:
        raise ValidationError("Password is already set")
    validate_password_strength(command.new_password)
    updated = evolve(person, password_hash=hash_password(command.new_password))
    await uow.persons.save(updated)
    await uow.commit()
    return LoginResult(person=updated, token=create_token(updated.id))


async def change_password(
    uow: UnitOfWorkProtocol,
    person_id: UUID,
    current_password: str,
    new_password: str,
    *,
    verify_password: Callable[[str, str], bool],
    hash_password: Callable[[str], str],
) -> None:
    """Change a person's password after a check of the current one."""
    person = await require_by_id(uow.persons.get_by_id, person_id, "Person")
    if not person.password_hash or not verify_password(
        current_password, person.password_hash
    ):
        raise AuthenticationError("Current password is incorrect")
    validate_password_strength(new_password)
    await uow.persons.save(evolve(person, password_hash=hash_password(new_password)))
    await uow.commit()


async def reset_partner_password(
    uow: UnitOfWorkProtocol,
    requester_person_id: UUID,
    new_password: str,
    *,
    hash_password: Callable[[str], str],
) -> None:
    """Set the partner's password."""
    partner = next(
        (p for p in await uow.persons.get_all() if p.id != requester_person_id),
        None,
    )
    if partner is None:
        raise NotFoundError("Partner not found")
    validate_password_strength(new_password)
    await uow.persons.save(evolve(partner, password_hash=hash_password(new_password)))
    await uow.commit()
