"""Undoing an agent's capture filing opens exactly the capture it filed, for that
capture's person or the item's owner, while the tracker is open."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from src.application.use_cases._shared.tracker_writes import WriteContext
from src.application.use_cases.work.held import undo_change
from src.config.settings import get_settings
from src.domain.entities.work import TrackerChange, WorkCapture
from src.domain.exceptions import ForbiddenError, TrackerClosedError
from tests.fixtures.factories import (
    ALICE,
    BOB,
    make_agent_context,
    make_capture,
    make_person_context,
    make_work_item,
)
from tests.fixtures.mocks import make_mock_uow

PROJECT = make_work_item(
    type="project", title="Fence", parent_id=None, owner_person_id=ALICE.id
)
TASK = make_work_item(ref=4, title="Buy posts", parent_id=PROJECT.id)
FIRST = make_capture(text="Same words", filed_item_id=TASK.id)
SECOND = make_capture(text="Same words", filed_item_id=TASK.id)


def _filing(capture: WorkCapture) -> TrackerChange:
    return TrackerChange(
        id=uuid4(),
        at=datetime(2026, 12, 10, tzinfo=UTC),
        actor_kind="agent",
        person_id=None,
        for_person_id=ALICE.id,
        token_name="checker",
        role="agent-write",
        channel="mcp",
        record_table="work_items",
        record_id=TASK.id,
        field="capture",
        value_read=str(capture.id),
        old_value=None,
        new_value=capture.text,
        why="It is about the posts",
        source="Captured on the daily notice, 2026-12-09",
        state="applied",
    )


def _uow(change: TrackerChange) -> AsyncMock:
    uow = make_mock_uow()
    captures = {c.id: c for c in (FIRST, SECOND)}
    uow.captures.get_by_id.side_effect = captures.get
    uow.captures.list_all.return_value = list(captures.values())
    uow.tracker_changes.get_by_id.return_value = change
    uow.tracker_changes.list_for_records.return_value = [change]
    uow.work_items.get_for_update.return_value = TASK
    uow.work_items.list_all.return_value = [PROJECT, TASK]
    return uow


async def test_reopens_only_the_capture_the_change_filed() -> None:
    change = _filing(SECOND)
    uow = _uow(change)
    assert await undo_change(uow, make_person_context(), change.id) is True
    [reopened] = [c.args[0] for c in uow.captures.save.await_args_list]
    assert (reopened.id, reopened.filed_item_id) == (SECOND.id, None)


async def test_someone_neither_the_captures_nor_the_items_owner_is_refused() -> None:
    change = _filing(SECOND)
    uow = _uow(change)
    with pytest.raises(ForbiddenError, match="another person's"):
        await undo_change(uow, make_person_context(BOB), change.id)
    uow.captures.save.assert_not_awaited()
    uow.commit.assert_not_awaited()


async def test_an_agent_cannot_undo_a_filing() -> None:
    change = _filing(SECOND)
    uow = _uow(change)
    with pytest.raises(ForbiddenError):
        await undo_change(uow, make_agent_context(), change.id)
    uow.captures.save.assert_not_awaited()


async def test_undo_is_refused_while_the_tracker_is_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    change = _filing(SECOND)
    uow = _uow(change)
    ctx: WriteContext = make_person_context()
    monkeypatch.setenv("TRACKER__OPEN", "false")
    get_settings.cache_clear()
    try:
        with pytest.raises(TrackerClosedError):
            await undo_change(uow, ctx, change.id)
    finally:
        monkeypatch.setenv("TRACKER__OPEN", "true")
        get_settings.cache_clear()
    uow.captures.save.assert_not_awaited()
