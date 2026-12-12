import pytest

from src.application.use_cases.auth import set_password
from src.domain.exceptions import NotFoundError, ValidationError
from tests.fixtures.factories import make_person
from tests.fixtures.mocks import fake_passwords, make_mock_uow


async def test_set_password_ends_every_session() -> None:
    uow = make_mock_uow()
    bob = make_person(name="Bob", password_hash="old", session_version=2)
    uow.persons.get_by_name.return_value = bob
    uow.persons.lock.return_value = bob

    await set_password(uow, "Bob", "newpass123", passwords=fake_passwords())

    saved = uow.persons.save.call_args[0][0]
    assert saved.password_hash == "hashed:newpass123"
    assert saved.session_version == 3
    uow.persons.lock.assert_awaited_once_with(bob.id)
    uow.commit.assert_called_once()


async def test_set_password_unknown_name() -> None:
    uow = make_mock_uow()
    uow.persons.get_by_name.return_value = None

    with pytest.raises(NotFoundError, match="No person named Nobody"):
        await set_password(uow, "Nobody", "newpass123", passwords=fake_passwords())


async def test_set_password_weak() -> None:
    uow = make_mock_uow()
    bob = make_person(name="Bob")
    uow.persons.get_by_name.return_value = bob
    uow.persons.lock.return_value = bob

    with pytest.raises(ValidationError, match="at least 8"):
        await set_password(uow, "Bob", "short", passwords=fake_passwords())

    uow.persons.save.assert_not_called()
