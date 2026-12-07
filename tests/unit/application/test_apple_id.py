import pytest

from src.application.use_cases.auth.apple_id import (
    AppleLoginCommand,
    AppleLoginUseCase,
    LinkAppleIdCommand,
    link_apple_id,
)
from src.domain.exceptions import AuthenticationError, DuplicateError, NotFoundError
from tests.fixtures.factories import make_person
from tests.fixtures.mocks import make_mock_uow

_SUB = "001234.abcdef.0001"


def _echo_save(uow) -> None:
    async def _save(entity):
        return entity

    uow.persons.save.side_effect = _save


async def test_apple_login_returns_linked_person_and_token() -> None:
    uow = make_mock_uow()
    alice = make_person(name="Alice", apple_sub=_SUB)
    uow.persons.get_by_apple_sub.return_value = alice

    result = await AppleLoginUseCase(create_token=lambda _pid: "tok").execute(
        AppleLoginCommand(apple_sub=_SUB), uow
    )

    assert result.person == alice
    assert result.token == "tok"
    uow.persons.get_by_apple_sub.assert_awaited_once_with(_SUB)


async def test_apple_login_rejects_unlinked_apple_id() -> None:
    uow = make_mock_uow()
    uow.persons.get_by_apple_sub.return_value = None

    with pytest.raises(AuthenticationError, match="not linked"):
        await AppleLoginUseCase(create_token=lambda _pid: "tok").execute(
            AppleLoginCommand(apple_sub=_SUB), uow
        )


async def test_link_sets_apple_sub_and_commits() -> None:
    uow = make_mock_uow()
    alice = make_person(name="Alice")
    uow.persons.get_by_id.return_value = alice
    uow.persons.get_by_apple_sub.return_value = None
    _echo_save(uow)

    person = await link_apple_id(
        LinkAppleIdCommand(person_id=alice.id, apple_sub=_SUB), uow
    )

    assert person.apple_sub == _SUB
    uow.commit.assert_awaited_once()


async def test_relinking_the_same_apple_id_is_allowed() -> None:
    uow = make_mock_uow()
    alice = make_person(name="Alice", apple_sub=_SUB)
    uow.persons.get_by_id.return_value = alice
    uow.persons.get_by_apple_sub.return_value = alice
    _echo_save(uow)

    person = await link_apple_id(
        LinkAppleIdCommand(person_id=alice.id, apple_sub=_SUB), uow
    )

    assert person.apple_sub == _SUB


async def test_link_rejects_apple_id_held_by_partner() -> None:
    uow = make_mock_uow()
    alice = make_person(name="Alice")
    bob = make_person(name="Bob", apple_sub=_SUB)
    uow.persons.get_by_id.return_value = alice
    uow.persons.get_by_apple_sub.return_value = bob

    with pytest.raises(DuplicateError):
        await link_apple_id(LinkAppleIdCommand(person_id=alice.id, apple_sub=_SUB), uow)

    uow.persons.save.assert_not_awaited()
    uow.commit.assert_not_awaited()


async def test_unlink_clears_apple_sub() -> None:
    uow = make_mock_uow()
    alice = make_person(name="Alice", apple_sub=_SUB)
    uow.persons.get_by_id.return_value = alice
    _echo_save(uow)

    person = await link_apple_id(
        LinkAppleIdCommand(person_id=alice.id, apple_sub=None), uow
    )

    assert person.apple_sub is None
    uow.persons.get_by_apple_sub.assert_not_awaited()


async def test_link_unknown_person_raises() -> None:
    uow = make_mock_uow()
    uow.persons.get_by_id.return_value = None
    person = make_person()

    with pytest.raises(NotFoundError):
        await link_apple_id(
            LinkAppleIdCommand(person_id=person.id, apple_sub=_SUB), uow
        )
