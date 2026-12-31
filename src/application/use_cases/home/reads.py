"""Reads of the home records: every record with its computed state, and one record's history."""

from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from typing import Final
from uuid import UUID

from attrs import define

from src.application.use_cases._shared.home_writes import require_item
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
from src.domain.home_order import outline
from src.domain.home_status import (
    Home,
    ItemStatusView,
    all_views,
    areas,
    build_home,
)
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol

SETTLED: Final = frozenset({"decided", "final"})
# The fields whose newest applied change the rules read: who last set a status, and
# who asked for what an item waits on.
_STATUS_FIELDS: Final = frozenset({"status", "ref"})
_ASK_FIELDS: Final = frozenset({"waiting_on_party_id", "asked_on"})


@define(frozen=True, slots=True)
class Settlement:
    """Who settled a decided or final decision since it was last open, and when the
    newest of them did. No one when no person's change settled it, as on import."""

    settled_by: tuple[UUID, ...]
    at: datetime | None


def settlements(changes: Sequence[Change]) -> dict[UUID, Settlement]:
    """Each record's settlement, from its changes (oldest first): the people whose
    applied status changes to Decided or Final are its newest status changes; an
    agent's names the person it acts for. An undo that brought a settlement back
    settles nothing: the changes it brought back say who did."""
    people: dict[UUID, list[UUID]] = {}
    at: dict[UUID, datetime] = {}
    ended: set[UUID] = set()
    for c in reversed(changes):
        if c.field != "status" or c.state != "applied" or c.record_id in ended:
            continue
        if c.new_value not in SETTLED:
            ended.add(c.record_id)
            continue
        if c.reverses_change_id is not None:
            continue
        found = people.setdefault(c.record_id, [])
        who = (
            c.person_id
            if c.actor_kind == "person"
            else c.for_person_id
            if c.actor_kind == "agent"
            else None
        )
        if who is not None:
            at.setdefault(c.record_id, c.at)
            found.extend([] if who in found else [who])
    return {r: Settlement(tuple(p), at.get(r)) for r, p in people.items()}


def _newest(changes: Iterable[Change], fields: frozenset[str]) -> dict[UUID, Change]:
    """Each record's newest change among ``changes`` (oldest first) to these fields."""
    return {c.record_id: c for c in changes if c.field in fields}


@define(frozen=True, slots=True)
class HomeRead:
    """Everything current, as of ``now``, and the few facts the rules read from the
    change log. The log itself is apart."""

    now: datetime
    home: Home
    views: Mapping[UUID, ItemStatusView]
    blockers: tuple[Blocker, ...]
    dates: tuple[ItemDate, ...]
    item_places: tuple[ItemPlace, ...]
    # Every party, the merged ones too: the history names them.
    parties: Mapping[UUID, Party]
    places: Mapping[UUID, Place]
    former_ids: Mapping[UUID, list[str]]
    # Each item's area: its own, its places', or its parent's.
    areas: Mapping[UUID, str | None]
    # Each record's newest applied change of its status or ref.
    last_status: Mapping[UUID, Change]
    # Each record's newest applied change of what it waits on or when that was asked.
    last_ask: Mapping[UUID, Change]
    # The settlement of each record whose newest applied status is Decided or Final.
    settled: Mapping[UUID, Settlement]
    # Each person's name.
    names: Mapping[UUID, str]
    # The phases in order, by position.
    phases: tuple[Phase, ...] = ()

    @property
    def items(self) -> Mapping[UUID, Item]:
        return self.home.items

    @property
    def outline(self) -> list[tuple[Item, int]]:
        """Every item in the Home pages' order, each with its depth under its
        project."""
        return outline(self.items.values(), self.phases)

    @property
    def live_parties(self) -> list[Party]:
        """The parties not merged into another, by name."""
        return [p for p in self.parties.values() if p.merged_into_id is None]


async def read_home(uow: UnitOfWorkProtocol, now: datetime | None = None) -> HomeRead:
    now = now or household_time()
    items = await uow.items.list_all()
    blockers = await uow.item_blockers.list_active()
    dates = await uow.item_dates.list_all()
    parties = {p.id: p for p in await uow.parties.list_all()}
    home = build_home(
        items, blockers, dates, await uow.changes.last_change_times(), parties.values()
    )
    item_places = await uow.item_places.list_active()
    places = {p.id: p for p in await uow.places.list_all()}
    # Only an applied change sets the current value. A settled or withdrawn one
    # applied, if at all, as a change of its own; an undone one has a newer change
    # that reverses it.
    newest = await uow.changes.newest_applied(_STATUS_FIELDS | _ASK_FIELDS)
    settling = [
        c.record_id for c in newest if c.field == "status" and c.new_value in SETTLED
    ]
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
        parties=parties,
        places=places,
        former_ids={i: f for i, f in former_ids.items() if f},
        areas=areas(home, place_areas),
        last_status=_newest(newest, _STATUS_FIELDS),
        last_ask=_newest(newest, _ASK_FIELDS),
        settled=settlements(await uow.changes.list_applied(settling, "status")),
        names={p.id: p.name for p in await uow.persons.get_all()},
        phases=tuple(await uow.phases.list_all()),
    )


async def item_link(uow: UnitOfWorkProtocol, item_id: UUID) -> str:
    """The path where the item opens on the Home pages (``item_path``)."""
    return item_path(await require_item(uow, item_id))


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
