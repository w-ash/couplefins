import uuid

import pytest

from src.application.use_cases.persons import update_person
from src.domain.exceptions import NotFoundError
from tests.fixtures.factories import ALICE, make_person
from tests.fixtures.mocks import make_mock_uow


async def test_updates_adjustment_account() -> None:
    uow = make_mock_uow()
    person = ALICE
    uow.persons.lock.return_value = person
    uow.persons.save.return_value = make_person(
        id=person.id, name="Alice", adjustment_account="Shared Adjustments"
    )
    result = await update_person(
        uow, person_id=person.id, adjustment_account="Shared Adjustments"
    )

    assert result.adjustment_account == "Shared Adjustments"
    assert result.name == "Alice"
    # Locked: the whole-row save must never undo a concurrent password change.
    uow.persons.lock.assert_awaited_once_with(person.id)
    uow.persons.save.assert_called_once()
    uow.commit.assert_called_once()


async def test_updates_theme_preference() -> None:
    uow = make_mock_uow()
    person = ALICE
    uow.persons.lock.return_value = person
    uow.persons.save.return_value = make_person(
        id=person.id, name="Alice", theme_preference="dark"
    )
    result = await update_person(uow, person_id=person.id, theme_preference="dark")

    assert result.theme_preference == "dark"
    uow.persons.save.assert_called_once()
    uow.commit.assert_called_once()


async def test_no_changes_skips_save() -> None:
    uow = make_mock_uow()
    person = ALICE
    uow.persons.lock.return_value = person
    result = await update_person(uow, person_id=person.id)

    assert result.name == "Alice"
    uow.persons.save.assert_not_called()
    uow.commit.assert_not_called()


async def test_updates_chat_voice() -> None:
    uow = make_mock_uow()
    person = ALICE
    uow.persons.lock.return_value = person
    uow.persons.save.return_value = make_person(
        id=person.id, name="Alice", chat_voice="standard"
    )
    result = await update_person(uow, person_id=person.id, chat_voice="standard")

    assert result.chat_voice == "standard"
    uow.persons.save.assert_called_once()
    uow.commit.assert_called_once()


async def test_person_not_found_raises() -> None:
    uow = make_mock_uow()
    uow.persons.lock.return_value = None
    with pytest.raises(NotFoundError):
        await update_person(
            uow, person_id=uuid.uuid4(), adjustment_account="Shared Adjustments"
        )
