from unittest.mock import AsyncMock

import pytest

from src.application.use_cases.auth import LoginCommand, LoginResult, login
from src.domain.exceptions import AuthenticationError
from tests.fixtures.factories import make_person
from tests.fixtures.mocks import make_mock_uow

_HASHED = "$argon2id$fake-hash"


async def _login(
    uow: AsyncMock, name: str, password: str, *, verify_result: bool = True
) -> LoginResult:
    return await login(
        uow,
        LoginCommand(name=name, password=password),
        verify_password=lambda _plain, _hashed: verify_result,
        create_token=lambda _pid: "test-token",
    )


async def test_login_success() -> None:
    uow = make_mock_uow()
    alice = make_person(name="Alice", password_hash=_HASHED)
    uow.persons.get_by_name.return_value = alice

    result = await _login(uow, "Alice", "secret123")

    assert isinstance(result, LoginResult)
    assert result.person.name == "Alice"
    assert result.token == "test-token"


async def test_login_wrong_name() -> None:
    uow = make_mock_uow()
    uow.persons.get_by_name.return_value = None

    with pytest.raises(AuthenticationError, match="Invalid name or password"):
        await _login(uow, "Nobody", "secret123")


async def test_login_wrong_password() -> None:
    uow = make_mock_uow()
    alice = make_person(name="Alice", password_hash=_HASHED)
    uow.persons.get_by_name.return_value = alice

    with pytest.raises(AuthenticationError, match="Invalid name or password"):
        await _login(uow, "Alice", "wrongpass", verify_result=False)


async def test_login_no_password_set() -> None:
    uow = make_mock_uow()
    alice = make_person(name="Alice", password_hash="")
    uow.persons.get_by_name.return_value = alice

    with pytest.raises(AuthenticationError, match="Invalid name or password"):
        await _login(uow, "Alice", "secret123")
