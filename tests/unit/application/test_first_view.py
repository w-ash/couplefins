"""The first view credits a status only to a change that took effect."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

from attrs import evolve
import pytest

from src.application.use_cases.work.first_view import SECTION_LIMIT, first_view
from src.domain.entities.work import ChangeState, TrackerChange, WorkItem
from tests.fixtures.factories import make_person
from tests.fixtures.mocks import make_mock_uow

ALICE = make_person(name="Alice")
MADE = datetime(2026, 12, 1, tzinfo=UTC)
LATER = datetime(2026, 12, 9, tzinfo=UTC)
PROJECT = WorkItem(
    id=uuid4(),
    ref=1,
    type="project",
    title="Kitchen",
    parent_id=None,
    status="underway",
    owner_person_id=ALICE.id,
    created_at=MADE,
)
TASK = WorkItem(
    id=uuid4(),
    ref=2,
    type="task",
    title="Tile the backsplash",
    parent_id=PROJECT.id,
    status="open",
    created_at=MADE,
)


BASE = TrackerChange(
    id=uuid4(),
    at=MADE,
    actor_kind="person",
    person_id=ALICE.id,
    for_person_id=None,
    token_name=None,
    role=None,
    channel="web",
    record_table="work_items",
    record_id=TASK.id,
    field="ref",
    value_read=None,
    old_value=None,
    new_value="2",
    why="noted",
    source=None,
    state="applied",
)


def _change(
    at: datetime, field: str, new: str, state: ChangeState, **kw: object
) -> TrackerChange:
    return evolve(
        BASE, id=uuid4(), at=at, field=field, new_value=new, state=state, **kw
    )


def _agent(state: ChangeState, **kw: object) -> TrackerChange:
    return _change(
        LATER, "status", "done", state,
        actor_kind="agent", person_id=None, for_person_id=ALICE.id,
        token_name="checker", channel="mcp", source="shared photo", **kw,
    )  # fmt: skip


def _uow(
    changes: list[TrackerChange], extra: list[WorkItem] | None = None
) -> AsyncMock:
    uow = make_mock_uow()
    uow.persons.get_all.return_value = [ALICE]
    lists = {
        "work_items": [PROJECT, TASK, *(extra or [])],
        "work_dates": [],
        "places": [],
        "parties": [],
        "priority_lists": [],
        "captures": [],
    }
    for name, rows in lists.items():
        repo = AsyncMock()
        repo.list_all.return_value = rows
        setattr(uow, name, repo)
    for name in ("work_links", "work_item_places"):
        repo = AsyncMock()
        repo.list_active.return_value = []
        setattr(uow, name, repo)
    uow.former_ids = AsyncMock()
    uow.former_ids.list_all.return_value = {}
    uow.tracker_changes = AsyncMock()
    uow.tracker_changes.list_all.return_value = changes
    uow.tracker_changes.last_change_times.return_value = {}
    uow.tracker_changes.list_by_state.side_effect = lambda state: [
        c for c in changes if c.state == state
    ]
    uow.tracker_changes.list_by_actor.side_effect = lambda kind: [
        c for c in changes if c.actor_kind == kind
    ]
    return uow


async def _status_of_task(changes: list[TrackerChange]) -> tuple[object, ...]:
    view = await first_view(_uow(changes), ALICE.id)
    [line] = view.mine.lines
    assert line.item.id == TASK.id
    return line.status_by, line.status_source, line.status_at


MADE_BY_ALICE = BASE


async def test_an_applied_agent_change_is_credited() -> None:
    assert await _status_of_task([MADE_BY_ALICE, _agent("applied")]) == (
        "checker",
        "shared photo",
        LATER,
    )


@pytest.mark.parametrize(
    "agent",
    [
        _agent("held"),
        _agent("settled", settled_outcome="refused", settled_at=LATER),
    ],
    ids=["held", "refused"],
)
async def test_a_change_that_did_not_apply_is_not_credited(
    agent: TrackerChange,
) -> None:
    assert await _status_of_task([MADE_BY_ALICE, agent]) == ("Alice", None, MADE)


async def test_a_held_change_applied_on_settle_is_credited_to_the_settler() -> None:
    settled = _agent(
        "settled", settled_outcome="applied", settled_by_person_id=ALICE.id
    )
    applied_at = datetime(2026, 12, 10, tzinfo=UTC)
    applied = _change(applied_at, "status", "done", "applied")
    assert await _status_of_task([MADE_BY_ALICE, settled, applied]) == (
        "Alice",
        None,
        applied_at,
    )


def _more_tasks(count: int) -> list[WorkItem]:
    return [
        evolve(TASK, id=uuid4(), ref=10 + n, title=f"Job {n:02}") for n in range(count)
    ]


async def test_a_section_stops_at_the_limit_and_counts_the_rest_by_default() -> None:
    extra = _more_tasks(SECTION_LIMIT + 2)
    view = await first_view(_uow([BASE], extra), ALICE.id)
    assert len(view.mine.lines) == SECTION_LIMIT
    assert view.mine.more == 3


async def test_no_section_limit_keeps_every_line_in_the_same_order() -> None:
    extra = _more_tasks(SECTION_LIMIT + 2)
    capped = await first_view(_uow([BASE], extra), ALICE.id)
    full = await first_view(_uow([BASE], extra), ALICE.id, section_limit=None)
    assert len(full.mine.lines) == SECTION_LIMIT + 3
    assert full.mine.more == 0
    assert full.mine.lines[:SECTION_LIMIT] == capped.mine.lines
