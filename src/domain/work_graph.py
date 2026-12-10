"""The loop check (rule 1): no loop through blocked-by, parent, and option links together.

Each item has a start node and a finish node. An item starts before it finishes; a
blocker's finish comes before the item's start; a parent starts before its children
start, and its children finish before it finishes. An option is the parent of its work
and a decision the parent of its options, so option links are parent links. A blocker on
a parent reaches everything under it through the parent's start.

A write is refused when the graph it would make has a cycle.
"""

from collections.abc import Iterable, Mapping
from typing import Literal
from uuid import UUID

from attrs import define

type Node = tuple[UUID, Literal["start", "finish"]]


@define(frozen=True, slots=True)
class GraphItem:
    id: UUID
    parent_id: UUID | None


@define(frozen=True, slots=True)
class GraphLink:
    item_id: UUID
    blocker_id: UUID


def _edges(
    items: Iterable[GraphItem], links: Iterable[GraphLink]
) -> dict[Node, list[Node]]:
    edges: dict[Node, list[Node]] = {}

    def add(a: Node, b: Node) -> None:
        edges.setdefault(a, []).append(b)

    for item in items:
        add((item.id, "start"), (item.id, "finish"))
        if item.parent_id is not None:
            add((item.parent_id, "start"), (item.id, "start"))
            add((item.id, "finish"), (item.parent_id, "finish"))
    for link in links:
        add((link.blocker_id, "finish"), (link.item_id, "start"))
    return edges


def find_loop(
    items: Iterable[GraphItem], links: Iterable[GraphLink]
) -> list[UUID] | None:
    """The items along one loop, in order, or None when there is none."""
    edges = _edges(items, links)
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


def _dedupe(ids: list[UUID]) -> list[UUID]:
    seen: list[UUID] = []
    for i in ids:
        if i not in seen:
            seen.append(i)
    return seen


def loop_after(
    items: Mapping[UUID, GraphItem],
    links: Iterable[GraphLink],
    *,
    moved: GraphItem | None = None,
    added: Iterable[GraphLink] = (),
) -> list[UUID] | None:
    """The loop that a parent change (``moved``) or new links (``added``) would close."""
    graph = dict(items)
    if moved is not None:
        graph[moved.id] = moved
    return find_loop(graph.values(), [*links, *added])
