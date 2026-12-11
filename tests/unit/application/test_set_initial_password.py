from unittest.mock import AsyncMock

import pytest

from src.application.use_cases.auth import (
    LoginResult,
    SetInitialPasswordCommand,
    set_initial_password,
)
from src.domain.exceptions import AuthenticationError, ValidationError
from tests.fixtures.factories import make_person
from tests.fixtures.mocks import make_mock_uow

_TOKEN = "test-token"
_HASHED = "$argon2id$fake-hash"


async def _set(uow: AsyncMock, name: str, new_password: str) -> LoginResult:
    return await set_initial_password(
        uow,
        SetInitialPasswordCommand(name=name, new_password=new_password),
        hash_password=lambda _plain: _HASHED,
        create_token=lambda _pid: _TOKEN,
    )


async def test_set_initial_password_success() -> None:
    uow = make_mock_uow()
    alice = make_person(name="Alice", password_hash="")
    uow.persons.get_by_name.return_value = alice

    result = await _set(uow, "Alice", "longpassword")

    assert isinstance(result, LoginResult)
    assert result.person.name == "Alice"
    assert result.person.password_hash == _HASHED
    assert result.token == _TOKEN
    uow.persons.save.assert_awaited_once()
    uow.commit.assert_awaited_once()


async def test_set_initial_password_person_not_found() -> None:
    uow = make_mock_uow()
    uow.persons.get_by_name.return_value = None

    with pytest.raises(AuthenticationError, match="Person not found"):
        await _set(uow, "Nobody", "longpassword")


async def test_set_initial_password_already_set() -> None:
    uow = make_mock_uow()
    alice = make_person(name="Alice", password_hash=_HASHED)
    uow.persons.get_by_name.return_value = alice

    with pytest.raises(ValidationError, match="Password is already set"):
        await _set(uow, "Alice", "longpassword")


async def test_set_initial_password_too_short() -> None:
    uow = make_mock_uow()
    alice = make_person(name="Alice", password_hash="")
    uow.persons.get_by_name.return_value = alice

    with pytest.raises(ValidationError, match="at least 8 characters"):
        await _set(uow, "Alice", "short")
