from collections.abc import Callable
from uuid import UUID

from attrs import define, evolve

from src.application.use_cases._shared.entity_lookup import require_by_id
from src.application.use_cases.auth.login import LoginResult
from src.domain.entities.person import Person
from src.domain.exceptions import AuthenticationError, DuplicateError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


@define(frozen=True, slots=True)
class AppleLoginCommand:
    apple_sub: str


@define(slots=True)
class AppleLoginUseCase:
    """Log in the person whose linked Apple ID has this `sub`.

    An Apple ID that no person has linked never creates or matches a person.
    """

    create_token: Callable[[UUID], str]

    async def execute(
        self, command: AppleLoginCommand, uow: UnitOfWorkProtocol
    ) -> LoginResult:
        async with uow:
            person = await uow.persons.get_by_apple_sub(command.apple_sub)
            if person is None:
                raise AuthenticationError("This Apple ID is not linked to anyone")
            return LoginResult(person=person, token=self.create_token(person.id))


@define(frozen=True, slots=True)
class LinkAppleIdCommand:
    person_id: UUID
    apple_sub: str | None


async def link_apple_id(command: LinkAppleIdCommand, uow: UnitOfWorkProtocol) -> Person:
    """Link an Apple ID to a person, or unlink it when `apple_sub` is None."""
    async with uow:
        person = await require_by_id(uow.persons.get_by_id, command.person_id, "Person")
        if command.apple_sub is not None:
            holder = await uow.persons.get_by_apple_sub(command.apple_sub)
            if holder is not None and holder.id != person.id:
                raise DuplicateError("This Apple ID is linked to someone else")
        updated = await uow.persons.save(evolve(person, apple_sub=command.apple_sub))
        await uow.commit()
        return updated
