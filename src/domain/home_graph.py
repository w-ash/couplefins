"""The loop check (rule 1): no loop through blocked-by, parent, and option links together.

Each item has a start node and a finish node. An item starts before it finishes; a
blocker's finish comes before the item's start; a parent starts before its children
start, and its children finish before it finishes. An option is the parent of its work
and a decision the parent of its options, so option links are parent links. A blocker on
a parent reaches everything under it through the parent's start.

A merged item blocks through the item it was merged into, so a link to it counts as a
link to its survivor. A write is refused when the graph it would make has a cycle.
"""

from collections.abc import Iterable, Mapping
from typing import Literal
from uuid import UUID

from src.domain.entities.home import Item, survivor

type Node = tuple[UUID, Literal["start", "finish"]]


def _edges(
    parents: Mapping[UUID, UUID | None], blocks: Iterable[tuple[UUID, UUID]]
) -> dict[Node, list[Node]]:
    edges: dict[Node, list[Node]] = {}

    def add(a: Node, b: Node) -> None:
        edges.setdefault(a, []).append(b)

    for item_id, parent_id in parents.items():
        add((item_id, "start"), (item_id, "finish"))
        if parent_id is not None:
            add((parent_id, "start"), (item_id, "start"))
            add((item_id, "finish"), (parent_id, "finish"))
    for item_id, blocker_id in blocks:
        add((blocker_id, "finish"), (item_id, "start"))
    return edges


def find_loop(
    parents: Mapping[UUID, UUID | None], blocks: Iterable[tuple[UUID, UUID]]
) -> list[UUID] | None:
    """The items along one loop, in order, or None when there is none.

    ``parents`` maps each item to its parent; ``blocks`` holds (item, blocker) pairs.
    """
    edges = _edges(parents, blocks)
    white, grey, black = 0, 1, 2
    color: dict[Node, int] = {}
    for root in list(edges):
        if color.get(root, white) != white:
            continue
        stack: list[tuple[Node, int]] = [(root, 0)]
        path: list[Node] = [root]
        color[root] = grey
        while stack:
            node, index = stack[-1]
            nexts = edges.get(node, [])
            if index < len(nexts):
                stack[-1] = (node, index + 1)
                nxt = nexts[index]
                state = color.get(nxt, white)
                if state == grey:
                    cycle = path[path.index(nxt) :]
                    return _dedupe([n[0] for n in cycle])
                if state == white:
                    color[nxt] = grey
                    stack.append((nxt, 0))
                    path.append(nxt)
            else:
                color[node] = black
                stack.pop()
                path.pop()
    return None


def loop_in(
    items: Mapping[UUID, Item], blocks: Iterable[tuple[UUID, UUID]]
) -> list[UUID] | None:
    """A loop through the items' parents and the (item, blocker) pairs, each blocker
    read as its survivor, or None."""
    return find_loop(
        {i: x.parent_id for i, x in items.items()},
        [(i, survivor(b, items)) for i, b in blocks],
    )


def looping_blockers(
    items: Mapping[UUID, Item], blocks: Iterable[tuple[UUID, UUID]], item_id: UUID
) -> set[UUID]:
    """The items that may not block ``item_id``: a link from any of them would close
    a loop (``loop_in``). They are the items whose finish its start reaches: itself,
    what is under it, what is above it, and what waits on it."""
    edges = _edges(
        {i: x.parent_id for i, x in items.items()},
        [(i, survivor(b, items)) for i, b in blocks],
    )
    seen: set[Node] = set()
    stack: list[Node] = [(item_id, "start")]
    while stack:
        node = stack.pop()
        if node not in seen:
            seen.add(node)
            stack.extend(edges.get(node, []))
    return {i for i, end in seen if end == "finish"}


def _dedupe(ids: list[UUID]) -> list[UUID]:
    seen: list[UUID] = []
    for i in ids:
        if i not in seen:
            seen.append(i)
    return seen
