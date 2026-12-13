"""Filing a capture: onto an item or as a new one, in one write, by either person or
an agent acting for the capture's person."""

from unittest.mock import AsyncMock

import pytest

from src.application.use_cases._shared.tracker_writes import Actor
from src.application.use_cases.work.items import check_capture_actor
from src.application.use_cases.work.notices import (
    NewItem,
    dismiss_capture,
    file_capture,
)
from src.domain.entities.person import Person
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


async def test_an_agent_files_a_new_item_open_and_owned() -> None:
    capture = make_capture()
    uow = _uow(capture)
    item = await file_capture(
        uow, make_agent_context(), capture.id, NewItem("project", "Gate")
    )
    assert (item.status, item.owner_person_id) == ("open", capture.person_id)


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


@pytest.mark.parametrize("dismiss", [False, True], ids=["file", "dismiss"])
@pytest.mark.parametrize(
    ("capturer", "writer"), [(ALICE, BOB), (BOB, ALICE)], ids=["bob", "alice"]
)
async def test_the_other_person_acts_on_it_named_as_the_writer(
    dismiss: bool, capturer: Person, writer: Person
) -> None:
    capture = make_capture(person_id=capturer.id)
    uow = _uow(capture)
    uow.persons.get_by_id.return_value = capturer
    ctx = make_person_context(writer)
    if dismiss:
        await dismiss_capture(uow, ctx, capture.id, "Done already")
    else:
        await file_capture(uow, ctx, capture.id, TASK.id)
    assert not uow.captures.save.call_args.args[0].is_open
    assert {(c.person_id, c.source) for c in _changes(uow)} == {
        (writer.id, f"Captured by {capturer.name} on the daily notice, 2026-12-09")
    }


@pytest.mark.parametrize(
    ("actor", "allowed"),
    [
        (Actor.person(ALICE.id), True),
        (Actor.person(BOB.id), True),
        (make_agent_context().actor, True),
        (make_agent_context(for_person=BOB).actor, False),
        (Actor.importer("import", "importer"), False),
    ],
    ids=["capturer", "other-person", "agent-for-capturer", "agent-for-other", "import"],
)
def test_who_may_act_on_a_capture(actor: Actor, allowed: bool) -> None:
    if allowed:
        check_capture_actor(actor, make_capture())
    else:
        with pytest.raises(ForbiddenError):
            check_capture_actor(actor, make_capture())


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
