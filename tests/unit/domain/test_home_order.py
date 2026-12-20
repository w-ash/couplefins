"""The order of the items: groups, places in them, and the outline."""

from uuid import UUID, uuid4

from src.domain.entities.home import Item, Phase
from src.domain.home_order import (
    ProjectGroup,
    StepGroup,
    group_of,
    numbered,
    outline,
    placed,
)
from tests.fixtures.factories import ALICE, make_item

A, B, C, D = (UUID(int=n) for n in range(4))


def _project(title: str, **fields: object) -> Item:
    return make_item(
        type="project",
        title=title,
        parent_id=None,
        owner_person_id=ALICE.id,
        **fields,
    )


def test_group_of_a_project_is_its_phase_and_priority() -> None:
    phase = uuid4()
    roof = _project("Roof", phase_id=phase, priority="must")
    assert group_of(roof) == ProjectGroup(phase, "must")
    assert group_of(_project("Shed")) == ProjectGroup(None, None)


def test_group_of_a_step_is_its_parent() -> None:
    step = make_item()
    assert step.parent_id is not None
    assert group_of(step) == StepGroup(step.parent_id)


def test_placed_inserts_at_index_and_clamps_past_the_end() -> None:
    assert placed([A, B, C], D, 1) == [A, D, B, C]
    assert placed([A, B, C], A, 1) == [B, A, C], "counted without the item"
    assert placed([A, B, C], A, 9) == [B, C, A]


def test_placed_none_puts_last() -> None:
    assert placed([A, B, C], A, None) == [B, C, A]
    assert placed([], A, None) == [A]


def test_numbered_returns_only_shifted_ids() -> None:
    assert numbered([A, C, B], {A: 0, B: 1, C: 2}) == {C: 1, B: 2}
    assert numbered([A, B], {A: 0, B: None}) == {B: 1}


def test_ascending_inserts_give_the_order_sent() -> None:
    order = [A, B, C, D]
    for n, item in enumerate(sent := [C, A, D, B]):
        order = placed(order, item, n)
    assert order == sent


def test_outline_puts_no_phase_and_no_priority_last() -> None:
    soon, later = (Phase(id=uuid4(), name=n, position=0) for n in ("Soon", "Later"))
    second = _project("Second", phase_id=soon.id, priority="must", position=1)
    items = [
        _project("No phase", priority="must", position=0),
        _project("Later must", phase_id=later.id, priority="must", position=0),
        _project("No priority", phase_id=soon.id, position=0),
        _project("Wont", phase_id=soon.id, priority="wont", position=0),
        second,
        _project("First", phase_id=soon.id, priority="must", position=0),
        step := make_item(title="Step 1", parent_id=second.id, position=1),
        make_item(title="No position", parent_id=second.id),
        make_item(title="Step 0", parent_id=second.id, position=0),
        make_item(title="Under step 1", parent_id=step.id, position=0),
    ]
    assert [(i.title, depth) for i, depth in outline(items, [soon, later])] == [
        ("First", 0),
        ("Second", 0),
        ("Step 0", 1),
        ("Step 1", 1),
        ("Under step 1", 2),
        ("No position", 1),
        ("Wont", 0),
        ("No priority", 0),
        ("Later must", 0),
        ("No phase", 0),
    ]
