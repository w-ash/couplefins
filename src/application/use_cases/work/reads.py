"""Reads of the tracker: every record with its computed state, and one record's history."""

from collections.abc import Iterable, Mapping
from datetime import date, datetime
from uuid import UUID

from attrs import define

from src.application.use_cases._shared.household_clock import household_time
from src.application.use_cases._shared.tracker_writes import (
    DATES,
    ITEMS,
    as_text,
    field_value,
    require_item,
)
from src.domain.entities.work import (
    ItemDate,
    ItemPlace,
    Party,
    Phase,
    Place,
    PriorityList,
    TrackerChange,
    WorkItem,
    WorkLink,
    parse_ref,
)
from src.domain.exceptions import NotFoundError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.work_status import (
    ItemStatusView,
    Tracker,
    all_views,
    areas,
    build_tracker,
)


@define(frozen=True, slots=True)
class TrackerRead:
    """Everything current, as of ``now``. History is apart, in the change log."""

    now: datetime
    tracker: Tracker
    views: Mapping[UUID, ItemStatusView]
    links: tuple[WorkLink, ...]
    dates: tuple[ItemDate, ...]
    item_places: tuple[ItemPlace, ...]
    parties: Mapping[UUID, Party]
    places: Mapping[UUID, Place]
    former_ids: Mapping[UUID, list[str]]
    priority_lists: tuple[PriorityList, ...]
    # Each item's area: its own, its places', or its parent's.
    areas: Mapping[UUID, str | None]
    # The whole change log, oldest first.
    changes: tuple[TrackerChange, ...]
    # Each person's name.
    names: Mapping[UUID, str]
    # Each item's first recorded start and finish: the fixed baseline a timeline shows
    # a moved date against.
    baselines: Mapping[UUID, Mapping[str, date]] = {}
    # The phases in order, by position.
    phases: tuple[Phase, ...] = ()

    @property
    def items(self) -> Mapping[UUID, WorkItem]:
        return self.tracker.items


async def read_tracker(
    uow: UnitOfWorkProtocol, now: datetime | None = None
) -> TrackerRead:
    now = now or household_time()
    items = await uow.work_items.list_all()
    links = await uow.work_links.list_active()
    dates = await uow.work_dates.list_all()
    parties = await uow.parties.list_all()
    tracker = build_tracker(
        items, links, dates, await uow.tracker_changes.last_change_times(), parties
    )
    item_places = await uow.work_item_places.list_active()
    places = {p.id: p for p in await uow.places.list_all()}
    changes = await uow.tracker_changes.list_all()
    place_areas: dict[UUID, list[str | None]] = {}
    for ip in item_places:
        place_areas.setdefault(ip.item_id, []).append(places[ip.place_id].area_key)
    return TrackerRead(
        now=now,
        tracker=tracker,
        views=all_views(tracker, now),
        links=tuple(links),
        dates=tuple(dates),
        item_places=tuple(item_places),
        parties={p.id: p for p in parties},
        places=places,
        former_ids=await uow.former_ids.list_all(),
        priority_lists=tuple(await uow.priority_lists.list_all()),
        areas=areas(tracker, place_areas),
        changes=tuple(changes),
        names={p.id: p.name for p in await uow.persons.get_all()},
        phases=tuple(await uow.phases.list_all()),
        baselines=baselines(changes),
    )


def baselines(changes: Iterable[TrackerChange]) -> dict[UUID, dict[str, date]]:
    """The first value each item's start and finish were set to, from the change log."""
    found: dict[UUID, dict[str, date]] = {}
    for c in changes:
        if c.record_table == DATES and c.field in {"start", "finish"} and c.new_value:
            found.setdefault(c.record_id, {}).setdefault(
                c.field, date.fromisoformat(c.new_value)
            )
    return found


@define(frozen=True, slots=True)
class HeldChange:
    """A change held on an item, with the value its field holds now."""

    change: TrackerChange
    current: str | None


def held_by_item(read: TrackerRead) -> dict[UUID, list[HeldChange]]:
    """Each item's held changes, newest first, each with its field's value now."""
    found: dict[UUID, list[HeldChange]] = {}
    for c in reversed(read.changes):
        item = read.items.get(c.record_id)
        if c.state != "held" or item is None:
            continue
        if c.record_table == ITEMS:
            current = as_text(field_value(item, c.field))
        elif c.record_table == DATES:
            dates = read.tracker.dates.get(item.id, {})
            current = as_text(
                next((d.value for k, d in dates.items() if k == c.field), None)
            )
        else:
            continue
        found.setdefault(item.id, []).append(HeldChange(c, current))
    return found


async def find_item(uow: UnitOfWorkProtocol, key: str) -> WorkItem:
    """An item by ``W-<n>``, a former ID, or its UUID."""
    ref = parse_ref(key)
    if ref is not None:
        found = await uow.work_items.get_by_ref(ref)
        if found is not None:
            return found
    by_former = await uow.former_ids.item_for(key.strip())
    if by_former is not None:
        return await require_item(uow, by_former)
    try:
        return await require_item(uow, UUID(key))
    except ValueError:
        raise NotFoundError(f"No item {key}") from None


async def list_phases(uow: UnitOfWorkProtocol) -> list[Phase]:
    """Every phase in order: by position, then name."""
    return await uow.phases.list_all()


async def record_history(
    uow: UnitOfWorkProtocol, record_id: UUID
) -> list[TrackerChange]:
    """A record's changes, newest first."""
    return await uow.tracker_changes.list_for_records([record_id])
