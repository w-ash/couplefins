"""Ending a blocker by the two items it links, as an agent names it."""

from unittest.mock import AsyncMock
from uuid import uuid4

from src.application.use_cases.home.blockers import end_item_blocker
from src.domain.entities.home import Blocker, Item
from tests.fixtures.factories import make_item, make_person_context
from tests.fixtures.mocks import make_mock_uow


def _uow(waiting: Item, blocking: Item) -> tuple[AsyncMock, Blocker]:
    link = Blocker(
        id=uuid4(),
        item_id=waiting.id,
        blocker_id=blocking.id,
        added_change_id=None,
        ended_change_id=None,
    )
    uow = make_mock_uow()
    uow.item_blockers.list_active.return_value = [link]
    uow.item_blockers.get_by_id.return_value = link
    uow.items.get_by_id.return_value = blocking
    return uow, link


async def test_ends_the_link_and_names_the_change_that_ended_it() -> None:
    waiting, blocking = make_item(ref=7), make_item(ref=8)
    uow, link = _uow(waiting, blocking)

    assert await end_item_blocker(uow, make_person_context(), waiting.id, blocking.id)

    [saved] = uow.item_blockers.save.await_args.args
    assert (saved.id, saved.is_active) == (link.id, False)
    uow.commit.assert_awaited_once()


async def test_a_link_the_other_way_is_not_ended() -> None:
    waiting, blocking = make_item(ref=7), make_item(ref=8)
    uow, _ = _uow(waiting, blocking)

    ended = await end_item_blocker(uow, make_person_context(), blocking.id, waiting.id)

    assert ended is False
    uow.item_blockers.save.assert_not_awaited()
    uow.commit.assert_not_awaited()
