from unittest.mock import AsyncMock
import uuid

import pytest

from src.application.use_cases.auth import change_password
from src.domain.exceptions import AuthenticationError, ValidationError
from tests.fixtures.factories import make_person
from tests.fixtures.mocks import make_mock_uow

_PERSON_ID = uuid.uuid4()
_HASHED = "$argon2id$fake-hash"


async def _change(
    uow: AsyncMock, current: str, new: str, *, verify_result: bool = True
) -> None:
    await change_password(
        uow,
        _PERSON_ID,
        current,
        new,
        verify_password=lambda _plain, _hashed: verify_result,
        hash_password=lambda p: f"hashed:{p}",
    )


async def test_change_password_success() -> None:
    uow = make_mock_uow()
    alice = make_person(id=_PERSON_ID, name="Alice", password_hash=_HASHED)
    uow.persons.get_by_id.return_value = alice
    uow.persons.save.return_value = alice

    await _change(uow, "oldpass123", "newpass123")

    uow.persons.save.assert_called_once()
    saved = uow.persons.save.call_args[0][0]
    assert saved.password_hash == "hashed:newpass123"
    uow.commit.assert_called_once()


async def test_change_password_wrong_current() -> None:
    uow = make_mock_uow()
    alice = make_person(id=_PERSON_ID, name="Alice", password_hash=_HASHED)
    uow.persons.get_by_id.return_value = alice

    with pytest.raises(AuthenticationError, match="Current password is incorrect"):
        await _change(uow, "wrongpass", "newpass123", verify_result=False)

    uow.persons.save.assert_not_called()


async def test_change_password_weak_new_password() -> None:
    uow = make_mock_uow()
    alice = make_person(id=_PERSON_ID, name="Alice", password_hash=_HASHED)
    uow.persons.get_by_id.return_value = alice

    with pytest.raises(ValidationError, match="at least 8"):
        await _change(uow, "oldpass123", "short")

    uow.persons.save.assert_not_called()
