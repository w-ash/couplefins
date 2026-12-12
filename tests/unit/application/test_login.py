from unittest.mock import AsyncMock

import pytest

from src.application.use_cases.auth import LoginCommand, LoginResult, login
from src.domain.entities.person import Person
from src.domain.exceptions import AuthenticationError
from tests.fixtures.factories import make_person
from tests.fixtures.mocks import fake_passwords, make_mock_uow

_HASHED = "$argon2id$fake-hash"


def _token(person: Person) -> str:
    return f"token:{person.name}:{person.session_version}"


async def _login(
    uow: AsyncMock, name: str, *, verify_result: bool = True
) -> LoginResult:
    return await login(
        uow,
        LoginCommand(name=name, password="secret123"),
        verify_password=fake_passwords(verify_result=verify_result).verify,
        create_token=_token,
    )


async def test_login_success_signs_at_the_current_session_number() -> None:
    uow = make_mock_uow()
    alice = make_person(name="Alice", password_hash=_HASHED, session_version=3)
    uow.persons.get_by_name.return_value = alice

    result = await _login(uow, "Alice")

    assert result.person.name == "Alice"
    assert result.token == "token:Alice:3"


async def test_login_wrong_name() -> None:
    uow = make_mock_uow()
    uow.persons.get_by_name.return_value = None

    with pytest.raises(AuthenticationError, match="Invalid name or password"):
        await _login(uow, "Nobody")


async def test_login_wrong_password() -> None:
    uow = make_mock_uow()
    uow.persons.get_by_name.return_value = make_person(
        name="Alice", password_hash=_HASHED
    )

    with pytest.raises(AuthenticationError, match="Invalid name or password"):
        await _login(uow, "Alice", verify_result=False)


async def test_login_no_password_set() -> None:
    uow = make_mock_uow()
    uow.persons.get_by_name.return_value = make_person(name="Alice", password_hash="")

    with pytest.raises(AuthenticationError, match="Invalid name or password"):
        await _login(uow, "Alice")
