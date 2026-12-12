"""A person's No to a Proposed item an agent filed from a capture reopens that
capture in the same write; Yes, and a No to any other Proposed item, do not."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

from src.application.use_cases.work.items import update_item
from src.domain.entities.work import TrackerChange
from tests.fixtures.factories import (
    ALICE,
    BOB,
    make_capture,
    make_person_context,
    make_work_item,
)
from tests.fixtures.mocks import make_mock_uow

PROJECT = make_work_item(
    type="project", title="Fence", parent_id=None, owner_person_id=ALICE.id
)
TASK = make_work_item(ref=4, title="Buy posts", parent_id=PROJECT.id, status="proposed")
CAPTURE = make_capture(text="Buy posts", filed_item_id=TASK.id)
NO = {"status": "dropped"}


def _filing(**over: object) -> TrackerChange:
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
        value_read=str(CAPTURE.id),
        old_value=None,
        new_value=CAPTURE.text,
        why="From the notice",
        source="Captured on the daily notice, 2026-12-09",
        state="applied",
        **over,
    )


def _uow(*changes: TrackerChange) -> AsyncMock:
    uow = make_mock_uow()
    uow.captures.get_by_id.return_value = CAPTURE
    uow.tracker_changes.list_for_records.return_value = list(changes)
    uow.work_items.get_for_update.return_value = TASK
    uow.work_items.list_all.return_value = [PROJECT, TASK]
    uow.work_items.save.side_effect = lambda item: item
    return uow


def _recorded(uow: AsyncMock) -> list[TrackerChange]:
    return [
        c
        for call in uow.tracker_changes.add_batch.await_args_list
        for c in call.args[0]
    ]


async def test_no_reopens_the_capture_and_records_both_changes() -> None:
    filing = _filing()
    uow = _uow(filing)
    await update_item(uow, make_person_context(), TASK.id, NO)
    [reopened] = [c.args[0] for c in uow.captures.save.await_args_list]
    assert (reopened.id, reopened.filed_item_id) == (CAPTURE.id, None)
    recorded = {(c.field, c.new_value): c.reverses_change_id for c in _recorded(uow)}
    assert recorded["status", "dropped"] is None
    assert recorded["capture", None] == filing.id
    assert recorded["filed_as", None] == filing.id
    uow.commit.assert_awaited_once()


async def test_yes_leaves_the_capture_filed() -> None:
    uow = _uow(_filing())
    await update_item(uow, make_person_context(), TASK.id, {"status": "open"})
    uow.captures.save.assert_not_awaited()


async def test_no_to_an_item_not_filed_from_a_capture_changes_nothing_else() -> None:
    uow = _uow()
    await update_item(uow, make_person_context(), TASK.id, NO)
    uow.captures.save.assert_not_awaited()
    assert [c.field for c in _recorded(uow)] == ["status"]


async def test_the_other_persons_no_reopens_the_capture_too() -> None:
    uow = _uow(_filing())
    await update_item(uow, make_person_context(BOB), TASK.id, NO)
    [reopened] = [c.args[0] for c in uow.captures.save.await_args_list]
    assert (reopened.id, reopened.filed_item_id) == (CAPTURE.id, None)
    assert {c.person_id for c in _recorded(uow)} == {BOB.id}
    uow.commit.assert_awaited_once()
