from unittest.mock import AsyncMock
import uuid

import pytest

from src.application.use_cases.auth import LoginResult, change_password
from src.domain.entities.person import Person
from src.domain.exceptions import IncorrectPasswordError, ValidationError
from tests.fixtures.factories import make_person
from tests.fixtures.mocks import fake_passwords, make_mock_uow

_PERSON_ID = uuid.uuid4()
_HASHED = "$argon2id$fake-hash"


def _token(person: Person) -> str:
    return f"token:{person.session_version}"


async def _change(
    uow: AsyncMock, current: str, new: str, *, verify_result: bool = True
) -> LoginResult:
    return await change_password(
        uow,
        _PERSON_ID,
        current,
        new,
        passwords=fake_passwords(verify_result=verify_result),
        create_token=_token,
    )


def _alice(uow: AsyncMock, *, password_hash: str = _HASHED) -> None:
    uow.persons.lock.return_value = make_person(
        id=_PERSON_ID,
        name="Alice",
        password_hash=password_hash,
        session_version=2,
        apple_sub="alices-apple",
    )


async def test_change_password_ends_other_sessions_and_signs_this_one() -> None:
    uow = make_mock_uow()
    _alice(uow)

    result = await _change(uow, "oldpass123", "newpass123")

    saved = uow.persons.save.call_args[0][0]
    assert saved.password_hash == "hashed:newpass123"
    assert saved.session_version == 3
    assert saved.apple_sub is None
    assert result.token == "token:3"
    assert result.person == saved
    uow.commit.assert_called_once()


async def test_change_password_wrong_current() -> None:
    uow = make_mock_uow()
    _alice(uow)

    with pytest.raises(IncorrectPasswordError, match="current password"):
        await _change(uow, "wrongpass", "newpass123", verify_result=False)

    uow.persons.save.assert_not_called()


async def test_change_password_without_a_password_set() -> None:
    uow = make_mock_uow()
    _alice(uow, password_hash="")

    with pytest.raises(IncorrectPasswordError):
        await _change(uow, "anything1", "newpass123")


async def test_change_password_weak_new_password() -> None:
    uow = make_mock_uow()
    _alice(uow)

    with pytest.raises(ValidationError, match="at least 8"):
        await _change(uow, "oldpass123", "short")

    uow.persons.save.assert_not_called()
