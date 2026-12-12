from unittest.mock import AsyncMock
import uuid

import pytest

from src.application.use_cases.auth import reset_partner_password
from src.domain.exceptions import (
    IncorrectPasswordError,
    NotFoundError,
    ValidationError,
)
from tests.fixtures.factories import make_person
from tests.fixtures.mocks import fake_passwords, make_mock_uow

_ALICE_ID = uuid.uuid4()
_BOB_ID = uuid.uuid4()


async def _reset(
    uow: AsyncMock, new_password: str, *, verify_result: bool = True
) -> None:
    await reset_partner_password(
        uow,
        _ALICE_ID,
        "alice-own-password",
        new_password,
        passwords=fake_passwords(verify_result=verify_result),
    )


def _couple(uow: AsyncMock) -> None:
    bob = make_person(
        id=_BOB_ID,
        name="Bob",
        password_hash="bob-hash",
        session_version=4,
        apple_sub="bobs-apple",
    )
    uow.persons.get_all.return_value = [
        make_person(id=_ALICE_ID, name="Alice", password_hash="alice-hash"),
        bob,
    ]
    uow.persons.lock.return_value = bob


async def test_reset_partner_password_ends_the_partners_sessions() -> None:
    uow = make_mock_uow()
    _couple(uow)

    await _reset(uow, "newpass123")

    saved = uow.persons.save.call_args[0][0]
    assert saved.id == _BOB_ID
    assert saved.password_hash == "hashed:newpass123"
    assert saved.session_version == 5
    assert saved.apple_sub is None
    uow.persons.lock.assert_awaited_once_with(_BOB_ID)
    uow.commit.assert_called_once()


async def test_reset_partner_needs_the_requesters_own_password() -> None:
    uow = make_mock_uow()
    _couple(uow)

    with pytest.raises(IncorrectPasswordError):
        await _reset(uow, "newpass123", verify_result=False)

    uow.persons.save.assert_not_called()


async def test_reset_partner_weak_password() -> None:
    uow = make_mock_uow()
    _couple(uow)

    with pytest.raises(ValidationError, match="at least 8"):
        await _reset(uow, "short")

    uow.persons.save.assert_not_called()


async def test_reset_partner_no_partner_found() -> None:
    uow = make_mock_uow()
    uow.persons.get_all.return_value = [make_person(id=_ALICE_ID, name="Alice")]

    with pytest.raises(NotFoundError, match="Partner not found"):
        await _reset(uow, "newpass123")
