"""Reads of the home records: every record with its computed state, and one record's history."""

from collections.abc import Mapping
from datetime import datetime
from uuid import UUID

from attrs import define

from src.application.use_cases._shared.home_writes import (
    require_item,
)
from src.application.use_cases._shared.household_clock import household_time
from src.domain.entities.home import (
    Blocker,
    Change,
    Item,
    ItemDate,
    ItemPlace,
    Party,
    Phase,
    Place,
    format_ref,
    item_path,
    parse_ref,
)
from src.domain.exceptions import NotFoundError
from src.domain.home_status import (
    Home,
    ItemStatusView,
    all_views,
    areas,
    build_home,
)
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


@define(frozen=True, slots=True)
class HomeRead:
    """Everything current, as of ``now``. History is apart, in the change log."""

    now: datetime
    home: Home
    views: Mapping[UUID, ItemStatusView]
    blockers: tuple[Blocker, ...]
    dates: tuple[ItemDate, ...]
    item_places: tuple[ItemPlace, ...]
    parties: Mapping[UUID, Party]
    places: Mapping[UUID, Place]
    former_ids: Mapping[UUID, list[str]]
    # Each item's area: its own, its places', or its parent's.
    areas: Mapping[UUID, str | None]
    # The whole change log, oldest first.
    changes: tuple[Change, ...]
    # Each person's name.
    names: Mapping[UUID, str]
    # The phases in order, by position.
    phases: tuple[Phase, ...] = ()

    @property
    def items(self) -> Mapping[UUID, Item]:
        return self.home.items


async def read_home(uow: UnitOfWorkProtocol, now: datetime | None = None) -> HomeRead:
    now = now or household_time()
    items = await uow.items.list_all()
    blockers = await uow.item_blockers.list_active()
    dates = await uow.item_dates.list_all()
    parties = await uow.parties.list_all()
    home = build_home(
        items, blockers, dates, await uow.changes.last_change_times(), parties
    )
    item_places = await uow.item_places.list_active()
    places = {p.id: p for p in await uow.places.list_all()}
    changes = await uow.changes.list_all()
    refs = {i.id: format_ref(i.ref) for i in items}
    # An unmerged item keeps the mapping of its own ref, for a later merge; it is not
    # one of its former IDs.
    former_ids = {
        item_id: [f for f in formers if f != refs.get(item_id)]
        for item_id, formers in (await uow.item_former_ids.list_all()).items()
    }
    place_areas: dict[UUID, list[str | None]] = {}
    for ip in item_places:
        place_areas.setdefault(ip.item_id, []).append(places[ip.place_id].area_key)
    return HomeRead(
        now=now,
        home=home,
        views=all_views(home, now),
        blockers=tuple(blockers),
        dates=tuple(dates),
        item_places=tuple(item_places),
        parties={p.id: p for p in parties},
        places=places,
        former_ids={i: f for i, f in former_ids.items() if f},
        areas=areas(home, place_areas),
        changes=tuple(changes),
        names={p.id: p.name for p in await uow.persons.get_all()},
        phases=tuple(await uow.phases.list_all()),
    )


async def item_link(uow: UnitOfWorkProtocol, item_id: UUID) -> str:
    """The path where the item opens on the Home pages (``item_path``)."""
    items = {i.id: i for i in await uow.items.list_all()}
    return item_path(items[item_id], items)


async def find_item(uow: UnitOfWorkProtocol, key: str) -> Item:
    """An item by ``W-<n>``, a former ID, or its UUID."""
    ref = parse_ref(key)
    if ref is not None:
        found = await uow.items.get_by_ref(ref)
        if found is not None:
            return found
    by_former = await uow.item_former_ids.item_for(key.strip())
    if by_former is not None:
        return await require_item(uow, by_former)
    try:
        return await require_item(uow, UUID(key))
    except ValueError:
        raise NotFoundError(f"No item {key}") from None


async def list_phases(uow: UnitOfWorkProtocol) -> list[Phase]:
    """Every phase in order: by position, then name."""
    return await uow.phases.list_all()


async def record_history(uow: UnitOfWorkProtocol, record_id: UUID) -> list[Change]:
    """A record's changes, newest first."""
    return await uow.changes.list_for_records([record_id])
