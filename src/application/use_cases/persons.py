"""The two partners: the couple's setup and each partner's preferences."""

from collections.abc import Awaitable, Callable
import uuid

import attrs
from attrs import define, field

from src.application.use_cases._shared.entity_lookup import require_by_id
from src.domain.auth import validate_password_strength
from src.domain.entities.person import Person, ThemePreference
from src.domain.exceptions import DuplicateError, ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.validators import not_blank


@define(frozen=True, slots=True)
class SetupCoupleCommand:
    name1: str = field(validator=not_blank)
    name2: str = field(validator=not_blank)
    password1: str = field(validator=not_blank)
    password2: str = field(validator=not_blank)


async def list_persons(uow: UnitOfWorkProtocol) -> list[Person]:
    """Both partners; none before setup."""
    return await uow.persons.get_all()


async def setup_couple(
    uow: UnitOfWorkProtocol,
    command: SetupCoupleCommand,
    *,
    hash_password: Callable[[str], Awaitable[str]],
) -> list[Person]:
    """Add the two partners, each with a password. Raise DuplicateError when
    the couple is set up already."""
    if await uow.persons.count() > 0:
        raise DuplicateError("Couple is already set up")
    if command.name1.strip().lower() == command.name2.strip().lower():
        raise ValidationError("Both names must be different")

    validate_password_strength(command.password1)
    validate_password_strength(command.password2)

    saved = await uow.persons.save_batch([
        Person(
            id=uuid.uuid4(),
            name=name.strip(),
            password_hash=await hash_password(password),
        )
        for name, password in (
            (command.name1, command.password1),
            (command.name2, command.password2),
        )
    ])
    await uow.commit()
    return saved


async def update_person(
    uow: UnitOfWorkProtocol,
    person_id: uuid.UUID,
    *,
    adjustment_account: str | None = None,
    theme_preference: ThemePreference | None = None,
    chat_voice: str | None = None,
) -> Person:
    """Change a partner's preferences. A preference given as None stays."""
    # Locked: the save writes the whole row, so an unlocked read could bring back
    # a password or session number that a concurrent change replaced.
    existing = await require_by_id(uow.persons.lock, person_id, "Person")
    changes = {
        name: value
        for name, value in (
            ("adjustment_account", adjustment_account),
            ("theme_preference", theme_preference),
            ("chat_voice", chat_voice),
        )
        if value is not None
    }
    if not changes:
        return existing
    saved = await uow.persons.save(attrs.evolve(existing, **changes))
    await uow.commit()
    return saved
