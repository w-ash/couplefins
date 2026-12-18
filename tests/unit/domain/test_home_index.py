"""The home's indexes give what a scan of every item and blocker gives."""

import random
from uuid import UUID, uuid4

from src.domain.entities.home import (
    UNFINISHED_STATUSES,
    Blocker,
    Item,
    ancestors,
    children,
    descendants,
    survivor,
)
from src.domain.home_status import (
    Home,
    build_home,
    tasks_waiting_on,
    unresolved_blockers,
)
from tests.fixtures.factories import ALICE, make_item


def _tree(seed: int) -> tuple[list[Item], list[Blocker]]:
    """Projects with decisions, options, and tasks nested under them, in a shuffled
    order, and blockers between random items, a few of them ended."""
    rnd = random.Random(seed)  # ruff: ignore[suspicious-non-cryptographic-random-usage] (a fixed tree)
    items: list[Item] = []
    for ref in range(1, 301):
        parent = rnd.choice(items) if items and rnd.random() > 0.1 else None
        kind = (
            "project"
            if parent is None
            else "option"
            if parent.type == "decision"
            else rnd.choice(["task", "task", "decision"])
        )
        owned = kind in {"project", "decision"}
        items.append(
            make_item(
                id=uuid4(),
                ref=ref,
                type=kind,
                title=f"Item {ref}",
                parent_id=parent.id if parent else None,
                status=rnd.choice(["open", "open", "done", "dropped", "on_hold"]),
                owner_person_id=ALICE.id if owned else None,
                pick="one" if kind == "decision" else None,
            )
        )
    rnd.shuffle(items)
    blockers = [
        Blocker(
            id=uuid4(),
            item_id=a.id,
            blocker_id=b.id,
            added_change_id=None,
            ended_change_id=uuid4() if rnd.random() < 0.1 else None,
        )
        for a, b in (rnd.sample(items, 2) for _ in range(200))
    ]
    return items, blockers


def _scanned_blockers(home: Home, item: Item) -> list[UUID]:
    """``unresolved_blockers`` by a scan of every blocker."""
    chain = {item.id, *(a.id for a in ancestors(item, home.items))}
    return [
        b.blocker_id
        for b in home.blockers
        if b.is_active
        and b.item_id in chain
        and (
            (blocker := home.items.get(survivor(b.blocker_id, home.items))) is None
            or not blocker.is_resolved
        )
    ]


def _scanned_waiting(home: Home, item_id: UUID) -> int:
    """``tasks_waiting_on`` by a scan of every item and blocker."""
    items = list(home.items.values())
    blocked = {b.item_id for b in home.blockers if b.blocker_id == item_id}
    waiting = blocked | {
        i.id for root in (item_id, *blocked) for i in descendants(root, items)
    }
    return sum(
        1
        for i in waiting
        if (task := home.items.get(i)) is not None
        and task.type == "task"
        and task.status in UNFINISHED_STATUSES
    )


def test_the_indexes_match_a_scan() -> None:
    for seed in range(5):
        items, blockers = _tree(seed)
        home = build_home(items, blockers, [], {})
        for item in items:
            assert home.children(item.id) == children(item.id, items)
            assert home.descendants(item.id) == descendants(item.id, items)
            assert unresolved_blockers(home, item) == _scanned_blockers(home, item)
            assert tasks_waiting_on(home, item.id) == _scanned_waiting(home, item.id)


def test_a_returned_list_leaves_the_index_alone() -> None:
    items, blockers = _tree(1)
    home = build_home(items, blockers, [], {})
    parent = next(i for i in items if home.children(i.id))
    home.children(parent.id).clear()
    assert home.children(parent.id) == children(parent.id, items)
