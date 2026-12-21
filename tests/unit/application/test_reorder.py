"""Putting an item in a place: what a drag records, what it refuses, and the order in
which a write that places an item takes its locks."""

from collections.abc import Awaitable, Callable, Sequence
from unittest.mock import AsyncMock
from uuid import uuid4

from attrs import evolve
import pytest

from src.application.use_cases._shared.home_writes import CreateItemCommand
from src.application.use_cases.home.agent_writes import (
    AgentMoveCommand,
    AgentOrderCommand,
    AgentRecordCommand,
    agent_apply_batch,
    agent_move_item,
    agent_undo_batch,
)
from src.application.use_cases.home.items import (
    create_item,
    merge_items,
    move_item,
    reorder_item,
    update_item,
)
from src.application.use_cases.home.notices import NewItem, file_capture
from src.application.use_cases.home.undo import undo_change
from src.domain.entities.home import Change, Item
from src.domain.exceptions import ValidationError
from src.domain.home_order import ProjectGroup, StepGroup
from tests.fixtures.factories import (
    ALICE,
    make_agent_change,
    make_agent_context,
    make_capture,
    make_item,
    make_person_context,
    make_project,
)
from tests.fixtures.mocks import make_mock_uow

FENCE, SHED = make_project("Fence", position=0), make_project("Shed", position=1)
GATE = make_project("Gate", position=0, priority="must")
POSTS, RAILS, PAINT = (
    make_item(title=title, parent_id=FENCE.id, position=n)
    for n, title in enumerate(("Set posts", "Hang rails", "Paint"))
)
STEPS = (POSTS, RAILS, PAINT)
ITEMS = (FENCE, SHED, GATE, *STEPS)
CTX = make_person_context()
IN_FENCE = StepGroup(FENCE.id)


class House:
    """A unit of work that holds the items, and the order of its locks (``log``)."""

    def __init__(self, items: Sequence[Item] = ITEMS) -> None:
        self.items = {i.id: i for i in items}
        self.log: list[str] = []
        self.uow: AsyncMock = make_mock_uow(persons=[ALICE])
        store = self.uow.items
        store.list_all.side_effect = lambda: list(self.items.values())
        store.get_by_id.side_effect = self.items.get
        store.next_refs.return_value = [7]
        store.get_for_update.side_effect = self._lock_row
        store.save.side_effect = self._save
        store.set_positions.side_effect = self._set_positions
        store.lock_graph.side_effect = lambda: self.log.append("graph")
        self.uow.parties.lock_names.side_effect = lambda: self.log.append("names")
        self.uow.phases.lock_names.side_effect = lambda: self.log.append("phases")
        self.uow.phases.list_all.return_value = []
        self.uow.phases.save.side_effect = lambda phase: phase
        self.uow.item_blockers.list_active.return_value = []
        self.uow.item_former_ids.list_all.return_value = {}
        self.uow.item_former_ids.item_for.return_value = None

    def _lock_row(self, item_id: object) -> Item | None:
        self.log.append("row")
        return next((i for i in self.items.values() if i.id == item_id), None)

    def _save(self, item: Item) -> Item:
        self.items[item.id] = item
        return item

    def _set_positions(self, positions: dict[object, int]) -> None:
        for item in list(self.items.values()):
            if item.id in positions:
                self.items[item.id] = evolve(item, position=positions[item.id])

    def recorded(self) -> list[tuple[object, str, str | None, str | None]]:
        changes: list[Change] = [
            c
            for call in self.uow.changes.add_batch.call_args_list
            for c in call.args[0]
        ]
        return [(c.record_id, c.field, c.old_value, c.new_value) for c in changes]

    def steps(self) -> list[tuple[str, int | None]]:
        found = [i for i in self.items.values() if i.parent_id == FENCE.id]
        return sorted(((i.title, i.position) for i in found), key=lambda x: x[1] or 0)


async def test_a_drag_records_only_the_moved_rows_fields() -> None:
    house = House()
    first = await reorder_item(house.uow, CTX, PAINT.id, IN_FENCE, before_id=POSTS.id)
    assert house.recorded() == [(PAINT.id, "position", "2", "0")]
    assert first is not None
    assert first.record_id == PAINT.id
    assert house.steps() == [("Paint", 0), ("Set posts", 1), ("Hang rails", 2)]
    house.uow.items.set_positions.assert_awaited_once_with({POSTS.id: 1, RAILS.id: 2})

    house = House()
    await reorder_item(house.uow, CTX, GATE.id, ProjectGroup(None, None), SHED.id)
    assert house.recorded() == [
        (GATE.id, "priority", "must", None),
        (GATE.id, "position", "0", "1"),
    ]
    assert house.items[SHED.id].position == 2


async def test_a_new_group_records_the_place_even_when_its_number_is_the_same() -> None:
    house = House()
    await reorder_item(
        house.uow, CTX, FENCE.id, ProjectGroup(None, "must"), before_id=GATE.id
    )
    assert house.recorded() == [
        (FENCE.id, "priority", None, "must"),
        (FENCE.id, "position", "0", "0"),
    ]


async def test_a_drop_in_place_records_nothing() -> None:
    house = House()
    for before, after in ((PAINT.id, None), (None, POSTS.id)):
        dropped = await reorder_item(
            house.uow, CTX, RAILS.id, IN_FENCE, before_id=before, after_id=after
        )
        assert dropped is None
    assert house.recorded() == []
    house.uow.items.set_positions.assert_not_awaited()


async def test_neither_neighbor_puts_last() -> None:
    house = House()
    await reorder_item(house.uow, CTX, POSTS.id, IN_FENCE)
    assert house.steps() == [("Hang rails", 0), ("Paint", 1), ("Set posts", 2)]


@pytest.mark.parametrize(
    "positions", [(1, 2, 3), (0, 0, 1), (4, 4, None)], ids=["gap", "tie", "null"]
)
async def test_a_write_that_stays_in_its_group_keeps_its_place(
    positions: tuple[int | None, ...],
) -> None:
    """Whatever the stored numbers, the group keeps its order and is numbered again."""
    steps = [evolve(i, position=n) for i, n in zip(STEPS, positions, strict=True)]
    for step in steps:
        house = House([FENCE, *steps])
        await move_item(house.uow, CTX, step.id, "task", FENCE.id)
        assert house.steps() == [("Set posts", 0), ("Hang rails", 1), ("Paint", 2)]

    projects = [
        make_project(title, position=n)
        for title, n in zip(("Fence", "Shed", "Gate"), positions, strict=True)
    ]
    for project in projects:
        house = House(projects)
        await update_item(house.uow, CTX, project.id, {"priority": None})
        assert [house.items[p.id].position for p in projects] == [0, 1, 2]


@pytest.mark.parametrize("side", ["before_id", "after_id"])
async def test_neighbor_outside_the_group_is_refused(side: str) -> None:
    house = House()
    with pytest.raises(ValidationError, match="Gate is not in that group; reload"):
        await reorder_item(
            house.uow, CTX, FENCE.id, ProjectGroup(None, None), **{side: GATE.id}
        )
    with pytest.raises(ValidationError, match="before or after another one"):
        await reorder_item(house.uow, CTX, POSTS.id, IN_FENCE, **{side: POSTS.id})
    house.uow.commit.assert_not_awaited()


async def test_a_project_sent_a_step_group_is_refused() -> None:
    house = House()
    for item, group in ((SHED, IN_FENCE), (POSTS, ProjectGroup(None, None))):
        with pytest.raises(ValidationError, match="among projects"):
            await reorder_item(house.uow, CTX, item.id, group)
    house.uow.commit.assert_not_awaited()


async def _undo_a_position(uow: AsyncMock) -> None:
    change = make_agent_change(
        record_id=PAINT.id, field="position", old_value="1", new_value="2"
    )
    uow.changes.get_by_id.return_value = change
    uow.changes.list_for_records.return_value = [change]
    uow.changes.list_by_actor_between.return_value = [change]
    assert await undo_change(uow, CTX, change.id) is True


async def _file(uow: AsyncMock) -> None:
    uow.captures.get_by_id.return_value = make_capture()
    await file_capture(uow, CTX, uuid4(), NewItem("task", "Oil it", FENCE.id))


async def _batch(uow: AsyncMock) -> None:
    ctx = make_agent_context()
    phase = AgentRecordCommand(ctx, None, {"name": "Move-in", "position": 0})
    order = AgentOrderCommand(str(POSTS.id), {"position": 1})
    await agent_apply_batch(uow, ctx, [phase, order])


async def _undo_batch(uow: AsyncMock) -> None:
    change = make_agent_change(
        record_id=PAINT.id, field="position", old_value="1", new_value="2"
    )
    uow.changes.get_by_id.return_value = change
    uow.changes.list_by_actor_between.return_value = [change]
    await agent_undo_batch(uow, make_agent_context(), change.id)


WRITES: dict[str, Callable[[AsyncMock], Awaitable[object]]] = {
    "create": lambda u: create_item(
        u, CreateItemCommand("task", "Oil it", FENCE.id, CTX)
    ),
    "update": lambda u: update_item(u, CTX, POSTS.id, {"position": 1}),
    "priority": lambda u: update_item(u, CTX, SHED.id, {"priority": "must"}),
    "move": lambda u: move_item(u, CTX, POSTS.id, "task", SHED.id),
    "merge": lambda u: merge_items(u, CTX, PAINT.id, RAILS.id),
    "reorder": lambda u: reorder_item(u, CTX, POSTS.id, IN_FENCE),
    "agent move": lambda u: agent_move_item(
        u, make_agent_context(), AgentMoveCommand(str(POSTS.id), "task", str(SHED.id))
    ),
    "batch": _batch,
    "filing": _file,
    "undo": _undo_a_position,
    "undo batch": _undo_batch,
}


@pytest.mark.parametrize("write", WRITES)
async def test_order_writes_lock_names_then_graph_before_a_row(write: str) -> None:
    house = House()
    await WRITES[write](house.uow)
    assert house.log[:2] == ["names", "graph"]
    groups: dict[object, list[int | None]] = {}
    for item in house.items.values():
        key = item.parent_id or (item.phase_id, item.priority)
        groups.setdefault(key, []).append(item.position)
    for positions in groups.values():
        assert sorted(p for p in positions if p is not None) == list(
            range(len(positions))
        )
