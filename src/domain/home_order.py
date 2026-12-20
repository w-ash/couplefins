"""The order of the items: the group each is in, and its place in the group.

A project's group is its phase and priority, where no phase and no priority are groups
too; any other item's group is its parent. A group holds every member, whatever its
status, at the positions 0, 1, 2, with no gap and no tie. A list shows some of a group's
members, so the numbers it shows can skip.
"""

from collections.abc import Iterable, Mapping, Sequence
from typing import ClassVar, Literal
from uuid import UUID

from attrs import define

from src.domain.entities.home import PRIORITIES, Item, Phase, Priority, by_parent


@define(frozen=True, slots=True)
class ProjectGroup:
    """The projects of one phase and priority."""

    kind: ClassVar[Literal["project"]] = "project"
    phase_id: UUID | None
    priority: Priority | None


@define(frozen=True, slots=True)
class StepGroup:
    """The items directly under one item."""

    kind: ClassVar[Literal["step"]] = "step"
    parent_id: UUID


type OrderGroup = ProjectGroup | StepGroup


def group_of(item: Item) -> OrderGroup:
    if item.parent_id is None:
        return ProjectGroup(item.phase_id, item.priority)
    return StepGroup(item.parent_id)


def by_position(items: Iterable[Item]) -> list[Item]:
    """The items by position; one with none goes last."""
    return sorted(items, key=lambda i: (i.position is None, i.position or 0))


def members(group: OrderGroup, items: Iterable[Item]) -> list[UUID]:
    """The ids of the group's items, in order."""
    return [i.id for i in by_position(i for i in items if group_of(i) == group)]


def placed(order: Sequence[UUID], item_id: UUID, index: int | None) -> list[UUID]:
    """``order`` with the item at ``index``, counted without the item; None, or an index
    past the end, is last."""
    others = [i for i in order if i != item_id]
    at = len(others) if index is None else index
    return [*others[:at], item_id, *others[at:]]


def numbered(
    order: Sequence[UUID], positions: Mapping[UUID, int | None]
) -> dict[UUID, int]:
    """The new position of each item in ``order`` whose position is another one now."""
    return {i: n for n, i in enumerate(order) if positions.get(i) != n}


def outline(items: Iterable[Item], phases: Sequence[Phase]) -> list[tuple[Item, int]]:
    """Every item with its depth under its project: the projects by phase (in the order
    given, no phase last), priority (none last), and position, each followed by the
    items under it by position."""
    phase_rank = {p.id: n for n, p in enumerate(phases)}
    under = by_parent(by_position(items))

    def project_rank(project: Item) -> tuple[int, int]:
        return (
            phase_rank.get(project.phase_id, len(phases))
            if project.phase_id
            else len(phases),
            PRIORITIES.index(project.priority) if project.priority else len(PRIORITIES),
        )

    def walk(found: Iterable[Item], depth: int) -> list[tuple[Item, int]]:
        return [
            x
            for i in found
            for x in ((i, depth), *walk(under.get(i.id, ()), depth + 1))
        ]

    return walk(sorted(under.get(None, ()), key=project_rank), 0)
