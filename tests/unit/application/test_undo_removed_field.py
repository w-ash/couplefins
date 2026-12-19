"""A past agent write that changed a field items no longer have stays on the review
list with no Undo, and an undo of it is refused in plain words."""

from datetime import UTC, date, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

from attrs import evolve
import pytest

from src.application.use_cases.home.undo import agent_write, undo_change
from src.application.use_cases.home.undo_records import RecordsNow
from src.domain.entities.home import Change
from src.domain.exceptions import ValidationError
from tests.fixtures.factories import ALICE, make_item, make_person_context
from tests.fixtures.mocks import make_mock_uow

PROJECT = make_item(
    type="project", title="Fence", parent_id=None, owner_person_id=ALICE.id
)
OAK = uuid4()
TASK = make_item(
    ref=4,
    title="Renew the permit",
    parent_id=PROJECT.id,
    firm_due=date(2027, 2, 1),
    firm_due_set_by_party_id=OAK,
)
BASE = Change(
    id=uuid4(),
    at=datetime(2026, 12, 10, tzinfo=UTC),
    actor_kind="agent",
    person_id=None,
    for_person_id=ALICE.id,
    token_name="checker",
    role="agent-write",
    channel="mcp",
    record_kind="item",
    record_id=TASK.id,
    field="firm_due",
    value_read=None,
    old_value=None,
    new_value="2027-02-01",
    why="The city wrote",
    source="mail",
    state="applied",
)
# Newest first, as the log reads them.
WRITE = (
    evolve(BASE, id=uuid4(), field="miss_cost", new_value="a late fee"),
    evolve(BASE, id=uuid4(), field="firm_due_set_by_party_id", new_value=str(OAK)),
    BASE,
)


def _uow() -> AsyncMock:
    uow = make_mock_uow()
    uow.changes.get_by_id.return_value = WRITE[0]
    uow.changes.list_for_records.return_value = list(WRITE)
    uow.items.get_for_update.return_value = TASK
    uow.items.list_all.return_value = [PROJECT, TASK]
    return uow


async def test_an_undo_of_it_is_refused_and_writes_nothing() -> None:
    uow = _uow()
    for change in WRITE:
        uow.changes.get_by_id.return_value = change
        with pytest.raises(
            ValidationError, match="no longer have: it cannot be undone"
        ):
            await undo_change(uow, make_person_context(), change.id)
    uow.items.save.assert_not_awaited()
    uow.changes.save.assert_not_awaited()
    uow.commit.assert_not_awaited()


async def test_it_lists_for_review_with_no_undo() -> None:
    uow = _uow()
    items = {PROJECT.id: PROJECT, TASK.id: TASK}
    found = await agent_write(uow, WRITE, items, RecordsNow(uow))
    assert (found.changes, found.made, found.moved, found.undoable) == (
        WRITE,
        False,
        (),
        False,
    )
