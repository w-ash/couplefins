"""Filing a capture: onto an item or as a new one, in one write, by its person or an
agent acting for them."""

from unittest.mock import AsyncMock

import pytest

from src.application.use_cases._shared.tracker_writes import WriteContext
from src.application.use_cases.work.notices import (
    NewItem,
    check_filing,
    dismiss_capture,
    file_capture,
)
from src.domain.entities.work import TrackerChange, WorkCapture
from src.domain.exceptions import ForbiddenError, ValidationError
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
SOURCE = "Captured on the daily notice, 2026-12-09"


def _uow(capture: WorkCapture) -> AsyncMock:
    uow = make_mock_uow()
    uow.captures.get_by_id.return_value = capture
    uow.work_items.get_by_id.return_value = PROJECT
    uow.work_items.get_for_update.return_value = TASK
    uow.work_items.next_refs.return_value = [9]
    uow.work_items.save.side_effect = lambda item: item
    return uow


def _changes(uow: AsyncMock) -> list[TrackerChange]:
    return [
        c
        for call in uow.tracker_changes.add_batch.await_args_list
        for c in call.args[0]
    ]


async def test_a_person_files_a_capture_as_an_open_task() -> None:
    capture = make_capture()
    uow = _uow(capture)
    item = await file_capture(
        uow,
        make_person_context(),
        capture.id,
        NewItem("task", "Ask about the gate", PROJECT.id),
    )
    assert (item.status, item.ref, item.parent_id) == ("open", 9, PROJECT.id)
    filed: WorkCapture = uow.captures.save.call_args.args[0]
    assert filed.filed_item_id == item.id
    changes = _changes(uow)
    assert {c.source for c in changes} == {SOURCE}
    assert ("capture", "Ask about the gate") in {
        (c.field, c.new_value) for c in changes
    }
    assert ("filed_as", "W-9") in {(c.field, c.new_value) for c in changes}
    uow.commit.assert_awaited_once()


async def test_a_new_decision_a_person_files_is_theirs() -> None:
    capture = make_capture()
    uow = _uow(capture)
    item = await file_capture(
        uow,
        make_person_context(),
        capture.id,
        NewItem("decision", "Which gate", PROJECT.id),
    )
    assert (item.status, item.owner_person_id) == ("open", ALICE.id)


async def test_an_agent_files_a_new_item_proposed() -> None:
    capture = make_capture()
    uow = _uow(capture)
    item = await file_capture(
        uow, make_agent_context(), capture.id, NewItem("project", "Gate")
    )
    assert (item.status, item.owner_person_id) == ("proposed", None)


async def test_an_agent_files_onto_an_item_and_changes_no_field() -> None:
    capture = make_capture()
    uow = _uow(capture)
    item = await file_capture(
        uow, make_agent_context(label="sorter"), capture.id, TASK.id
    )
    assert item == TASK
    uow.work_items.save.assert_not_awaited()
    assert uow.captures.save.call_args.args[0].filed_item_id == TASK.id
    changes = _changes(uow)
    assert {(c.record_id, c.field) for c in changes} == {
        (TASK.id, "capture"),
        (capture.id, "filed_as"),
    }
    assert {(c.token_name, c.agent_label, c.source) for c in changes} == {
        ("checker", "sorter", SOURCE)
    }


async def test_check_filing_writes_nothing() -> None:
    capture = make_capture()
    uow = _uow(capture)
    filing = await check_filing(
        uow, make_agent_context(), capture.id, NewItem("task", "Gate", PROJECT.id)
    )
    assert filing.status == "proposed"
    onto = await check_filing(uow, make_agent_context(), capture.id, TASK.id)
    assert (onto.target, onto.status) == (TASK, "open")
    uow.captures.save.assert_not_awaited()
    uow.tracker_changes.add_batch.assert_not_awaited()
    uow.commit.assert_not_awaited()


@pytest.mark.parametrize(
    "ctx",
    [make_person_context(BOB), make_agent_context(for_person=BOB)],
    ids=["person", "agent"],
)
async def test_another_persons_capture_is_refused(ctx: WriteContext) -> None:
    capture = make_capture()
    uow = _uow(capture)
    with pytest.raises(ForbiddenError, match="another person's"):
        await file_capture(uow, ctx, capture.id, TASK.id)
    with pytest.raises(ForbiddenError):
        await dismiss_capture(uow, ctx, capture.id, "done")
    uow.commit.assert_not_awaited()


@pytest.mark.parametrize(
    "capture",
    [make_capture(filed_item_id=TASK.id), make_capture(dismissed_reason="done")],
    ids=["filed", "dismissed"],
)
async def test_a_closed_capture_is_refused(capture: WorkCapture) -> None:
    uow = _uow(capture)
    with pytest.raises(ValidationError, match="already filed or dismissed"):
        await file_capture(uow, make_agent_context(), capture.id, TASK.id)
    uow.commit.assert_not_awaited()


async def test_a_merged_item_takes_no_capture() -> None:
    capture = make_capture()
    uow = _uow(capture)
    uow.work_items.get_for_update.return_value = make_work_item(
        status="merged", merged_into_id=TASK.id
    )
    with pytest.raises(ValidationError, match="merged"):
        await file_capture(uow, make_person_context(), capture.id, TASK.id)


def test_a_new_item_needs_a_title() -> None:
    with pytest.raises(ValidationError, match="title"):
        NewItem("task", "  ", PROJECT.id)
