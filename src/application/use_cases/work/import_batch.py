"""The import: one batch of parties, places, items (with their dates, places, and former
IDs), links, and dated changes, applied whole or not at all, with every rule checked.

The private importer sends it through ``POST /api/ext/v1/tracker/import``. Each record
carries a ``key`` the importer keeps stable (a row's old ID); records name each other by
key, never by app id. The app keeps each key, so a record whose key it already holds is
counted unchanged and adds nothing: the same batch sent twice adds nothing the second
time. A new item's former ID already in use is refused, and so is a batch that would
close a loop. Each change records actor kind and channel ``import``; a dated change from
the old tracker keeps its own date. The import is the one tracker write allowed while the
tracker is closed.

The whole batch is checked in memory first, its changes recorded in the order the
records are checked. Then it is written with a fixed number of statements, whatever its
size: one read per kind of lookup, one for all the new refs, and one insert per table.
"""

from collections.abc import Callable, Mapping, Sequence
from datetime import date, datetime
import hashlib
from typing import Final
from uuid import UUID, uuid4

from attrs import define, field

from src.application.use_cases._shared.tracker_writes import (
    DATES,
    ITEMS,
    PARTIES,
    PLACES,
    ChangeRecorder,
    WriteContext,
    check_no_loop,
    new_date,
    new_item_place,
    new_link,
)
from src.domain.entities.work import (
    NOT_RECORDED,
    DateKind,
    ItemDate,
    ItemPlace,
    ItemStatus,
    ItemType,
    Party,
    PartyKind,
    Pick,
    Place,
    SharedWith,
    WorkItem,
    check_decider,
    check_fallback,
    check_not_inside_itself,
    check_parent,
    children,
    format_ref,
)
from src.domain.exceptions import ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol

IMPORTED: Final = "Imported from the previous tracker"
KINDS: Final = ("items", "links", "parties", "places", "changes")


@define(frozen=True, slots=True, kw_only=True)
class ImportParty:
    key: str
    name: str
    kind: PartyKind
    other_names: tuple[str, ...] = field(default=(), converter=tuple)
    member_of: str | None = None
    reach_by: str | None = None
    referred_by: str | None = None
    trade: str | None = None
    license: str | None = None
    person_id: UUID | None = None


@define(frozen=True, slots=True, kw_only=True)
class ImportPlace:
    key: str
    name: str
    other_names: tuple[str, ...] = field(default=(), converter=tuple)
    part_of: str | None = None
    area_key: str | None = None


@define(frozen=True, slots=True, kw_only=True)
class ImportDate:
    kind: DateKind
    value: date | None
    source: str = ""
    confirmed_on: date | None = None


@define(frozen=True, slots=True, kw_only=True)
class ImportItem:
    key: str
    type: ItemType
    title: str
    status: ItemStatus
    parent: str | None = None
    former_ids: tuple[str, ...] = field(default=(), converter=tuple)
    owner_person_id: UUID | None = None
    doer: str | None = None
    waiting_on: str | None = None
    asked_on: date | None = None
    expect_by: date | None = None
    target: date | None = None
    firm_due: date | None = None
    firm_due_set_by: str | None = None
    miss_cost: str | None = None
    lead_time_days: int | None = None
    area_key: str | None = None
    shared_with: SharedWith | None = None
    notes: str = ""
    pick: Pick | None = None
    decided_by: str | None = None
    outcome: str | None = None
    fallback: str | None = None
    replaces: str | None = None
    merged_into: str | None = None
    places: tuple[str, ...] = field(default=(), converter=tuple)
    dates: tuple[ImportDate, ...] = ()


@define(frozen=True, slots=True, kw_only=True)
class ImportLink:
    item: str
    blocker: str
    key: str | None = None

    @property
    def stable_key(self) -> str:
        return self.key or f"{self.item}>{self.blocker}"


@define(frozen=True, slots=True, kw_only=True)
class ImportChange:
    """One dated change from the old tracker, kept with its own date."""

    item: str
    at: datetime
    field: str
    old_value: str | None
    new_value: str | None
    why: str
    source: str | None = None
    key: str | None = None

    @property
    def stable_key(self) -> str:
        if self.key:
            return self.key
        body = "\x1f".join([
            self.item,
            self.at.isoformat(),
            self.field,
            self.old_value or "",
            self.new_value or "",
        ])
        return "sha256:" + hashlib.sha256(body.encode()).hexdigest()


@define(frozen=True, slots=True, kw_only=True)
class ImportBatch:
    parties: tuple[ImportParty, ...] = ()
    places: tuple[ImportPlace, ...] = ()
    items: tuple[ImportItem, ...] = ()
    links: tuple[ImportLink, ...] = ()
    changes: tuple[ImportChange, ...] = ()


@define(frozen=True, slots=True)
class ImportResult:
    """What the batch added and what was already there, per kind, and every item's ref."""

    added: Mapping[str, int]
    unchanged: Mapping[str, int]
    refs: Mapping[str, str]


def _unique[T](
    records: Sequence[T], key_of: Callable[[T], str], what: str
) -> dict[str, T]:
    found: dict[str, T] = {}
    for r in records:
        key = key_of(r)
        if key in found:
            raise ValidationError(f"Two {what} share the key {key}")
        found[key] = r
    return found


class _Ids:
    """Keys to app ids: those the app already holds, and those this batch adds."""

    def __init__(
        self, held: Mapping[str, UUID], keys: Sequence[str], what: str
    ) -> None:
        self.held = dict(held)
        self.new = {k: uuid4() for k in keys if k not in held}
        self._what = what

    def must(self, key: str) -> UUID:
        found = self.new.get(key) or self.held.get(key)
        if found is None:
            raise ValidationError(f"Unknown {self._what} key {key}")
        return found

    def get(self, key: str | None) -> UUID | None:
        return None if key is None else self.must(key)


def _built[**P, R](
    label: str, make: Callable[P, R], /, *args: P.args, **kwargs: P.kwargs
) -> R:
    """Build a record; a broken rule becomes a ValidationError naming the record."""
    try:
        return make(*args, **kwargs)
    except ValueError as e:
        raise ValidationError(f"{label}: {e}") from e


def _party_refs(batch: ImportBatch) -> set[str]:
    named = [
        *(k for p in batch.parties for k in (p.member_of, p.reach_by, p.referred_by)),
        *(k for i in batch.items for k in (i.doer, i.waiting_on, i.firm_due_set_by)),
    ]
    return {k for k in named if k}


def _place_refs(batch: ImportBatch) -> set[str]:
    named = [
        *(p.part_of for p in batch.places),
        *(k for i in batch.items for k in i.places),
    ]
    return {k for k in named if k}


def _item_refs(batch: ImportBatch) -> set[str]:
    named = [
        *(
            k
            for i in batch.items
            for k in (i.parent, i.fallback, i.replaces, i.merged_into)
        ),
        *(k for x in batch.links for k in (x.item, x.blocker)),
        *(c.item for c in batch.changes),
    ]
    return {k for k in named if k}


def _new_parties(
    rec: ChangeRecorder, parties: Mapping[str, ImportParty], ids: _Ids
) -> list[Party]:
    added: list[Party] = []
    for key, p in parties.items():
        if key not in ids.new:
            continue
        party = _built(
            f"Party {key}",
            Party,
            id=ids.new[key],
            name=p.name,
            kind=p.kind,
            other_names=p.other_names,
            member_of_id=ids.get(p.member_of),
            reach_by_id=ids.get(p.reach_by),
            referred_by_id=ids.get(p.referred_by),
            trade=p.trade,
            license=p.license,
            person_id=p.person_id,
        )
        rec.record_entity(PARTIES, None, party, party.id)
        added.append(party)
    return added


def _new_places(
    rec: ChangeRecorder, places: Mapping[str, ImportPlace], ids: _Ids
) -> list[Place]:
    added: list[Place] = []
    for key, pl in places.items():
        if key not in ids.new:
            continue
        place = _built(
            f"Place {key}",
            Place,
            id=ids.new[key],
            name=pl.name,
            other_names=pl.other_names,
            part_of_id=ids.get(pl.part_of),
            area_key=pl.area_key,
        )
        rec.record_entity(PLACES, None, place, place.id)
        added.append(place)
    return added


def _build_item(
    it: ImportItem, item_id: UUID, ref: int, items: _Ids, parties: _Ids, now: datetime
) -> WorkItem:
    return _built(
        f"Item {it.key}",
        WorkItem,
        id=item_id,
        ref=ref,
        type=it.type,
        title=it.title,
        parent_id=items.get(it.parent),
        status=it.status,
        owner_person_id=it.owner_person_id,
        doer_party_id=parties.get(it.doer),
        waiting_on_party_id=parties.get(it.waiting_on),
        asked_on=it.asked_on,
        expect_by=it.expect_by,
        target=it.target,
        firm_due=it.firm_due,
        firm_due_set_by_party_id=parties.get(it.firm_due_set_by),
        miss_cost=it.miss_cost,
        lead_time_days=it.lead_time_days,
        area_key=it.area_key,
        shared_with=it.shared_with,
        notes=it.notes,
        pick=it.pick or ("one" if it.type == "decision" else None),
        decided_by=it.decided_by,
        outcome=it.outcome,
        fallback_option_id=items.get(it.fallback),
        replaces_id=items.get(it.replaces),
        merged_into_id=items.get(it.merged_into),
        created_at=now,
    )


def _check_nesting(kind: str, parent_of: Mapping[UUID, UUID | None]) -> None:
    """No new party or place is inside itself. A held record names no new one, so such
    a loop runs through new records only."""
    for record_id in parent_of:
        _built(f"A new {kind}", check_not_inside_itself, record_id, parent_of, kind)


def _check_item(
    key: str,
    item: WorkItem,
    every: Mapping[UUID, WorkItem],
    person_ids: Sequence[UUID],
) -> None:
    """The rules a constraint cannot state: the parent suits the type, a decided
    decision names its choice, a decider is a person or not recorded only on a
    decided or final decision, and a fallback is one of its own options."""

    def get(item_id: UUID | None) -> WorkItem | None:
        return every.get(item_id) if item_id else None

    _built(f"Item {key}", check_parent, item.type, get(item.parent_id), item.status)
    _built(f"Item {key}", check_fallback, item, get(item.fallback_option_id))
    _built(f"Item {key}", check_decider, item, person_ids)
    if item.type == "decision" and item.status in {"decided", "final"}:
        chosen = [
            o
            for o in children(item.id, every.values())
            if o.type == "option" and o.status == "decided"
        ]
        if not chosen and not (item.outcome or "").strip():
            raise ValidationError(f"Item {key}: a decided decision names its choice")
    elif item.decided_by == NOT_RECORDED:
        raise ValidationError(
            f"Item {key}: only a decided or final decision has a decider not recorded"
        )


async def import_batch(  # ruff: ignore[too-many-locals, too-many-statements]
    uow: UnitOfWorkProtocol, ctx: WriteContext, batch: ImportBatch
) -> ImportResult:
    """Apply one batch whole or not at all; a key already held adds nothing."""
    if ctx.actor.kind != "import":
        raise ValidationError("Only the importer imports")
    rec = ChangeRecorder.start(ctx)
    parties = _unique(batch.parties, lambda r: r.key, "parties")
    places = _unique(batch.places, lambda r: r.key, "places")
    items = _unique(batch.items, lambda r: r.key, "items")
    links = _unique(batch.links, lambda r: r.stable_key, "links")
    changes = _unique(batch.changes, lambda r: r.stable_key, "changes")
    now = ctx.at
    imports = uow.tracker_imports
    # Keys this batch sends or names; a key from an earlier batch resolves too.
    party_keys = {*parties, *_party_refs(batch)}
    place_keys = {*places, *_place_refs(batch)}
    item_keys = {*items, *_item_refs(batch)}
    party_ids = _Ids(
        await imports.find("parties", sorted(party_keys)),
        list(parties),
        "party",
    )
    place_ids = _Ids(
        await imports.find("places", sorted(place_keys)), list(places), "place"
    )
    item_ids = _Ids(await imports.find("items", sorted(item_keys)), list(items), "item")
    held_links = await imports.find("links", list(links))
    held_changes = await imports.find("changes", list(changes))
    new_items = {k: v for k, v in items.items() if k in item_ids.new}
    formers = [f for i in new_items.values() for f in i.former_ids]
    if len(formers) != len(set(formers)):
        raise ValidationError("A former ID appears twice in the batch")
    in_use = await uow.former_ids.items_for(formers)
    for former in formers:
        if former in in_use:
            raise ValidationError(f"Former ID {former} is already in use")

    new_parties = _new_parties(rec, parties, party_ids)
    new_places = _new_places(rec, places, place_ids)
    _check_nesting("party", {p.id: p.member_of_id for p in new_parties})
    _check_nesting("place", {p.id: p.part_of_id for p in new_places})
    held_places = await uow.places.get_by_ids(list(place_ids.held.values()))
    every_place = {p.id: p for p in [*held_places, *new_places]}

    refs = await uow.work_items.next_refs(len(new_items))
    built = {
        key: _build_item(it, item_ids.new[key], ref, item_ids, party_ids, now)
        for (key, it), ref in zip(new_items.items(), refs, strict=True)
    }
    held = await uow.work_items.get_by_ids(list(item_ids.held.values()))
    every = {i.id: i for i in [*held, *built.values()]}
    person_ids = [p.id for p in await uow.persons.get_all()]
    for key, item in built.items():
        _check_item(key, item, every, person_ids)
        rec.record_entity(ITEMS, None, item, item.id)
        if new_items[key].former_ids:
            rec.record(ITEMS, item.id, "former_ids", None, new_items[key].former_ids)

    plan = [
        (key, item_ids.must(link.item), item_ids.must(link.blocker))
        for key, link in links.items()
        if key not in held_links
    ]
    all_items, active = await check_no_loop(
        uow, changed=list(built.values()), added=[(i, b) for _, i, b in plan]
    )
    by_id = {i.id: i for i in all_items}
    active_pairs = {(x.item_id, x.blocker_id) for x in active}
    new_links = [
        (key, new_link(rec, item_id, by_id[blocker_id]))
        for key, item_id, blocker_id in plan
        if (item_id, blocker_id) not in active_pairs
    ]

    dates: list[ItemDate] = []
    at_places: list[ItemPlace] = []
    for key, it in new_items.items():
        item_id = item_ids.new[key]
        for d in it.dates:
            dates.append(new_date(item_id, d.kind, d.value, d.source, d.confirmed_on))
            rec.record(DATES, item_id, d.kind, None, d.value)
        at_places.extend(
            new_item_place(rec, item_id, every_place[place_ids.must(k)])
            for k in it.places
        )

    new_changes: list[tuple[str, UUID]] = []
    for key, c in changes.items():
        if key in held_changes:
            continue
        change = rec.record(
            ITEMS,
            item_ids.must(c.item),
            c.field,
            c.old_value,
            c.new_value,
            at=c.at,
            why=c.why,
            source=c.source,
            force=True,
        )
        if change is not None:
            new_changes.append((key, change.id))

    # Each table after the tables its rows name.
    await uow.parties.add_batch(new_parties)
    await uow.places.add_batch(new_places)
    await uow.work_items.add_batch(list(built.values()))
    await uow.former_ids.add_batch([
        (f, item_ids.new[key]) for key, it in new_items.items() for f in it.former_ids
    ])
    await rec.save(uow)
    await uow.work_links.add_batch([link for _, link in new_links])
    await uow.work_dates.add_batch(dates)
    await uow.work_item_places.add_batch(at_places)
    # The record each new key names, by kind.
    keyed = {
        "parties": list(party_ids.new.items()),
        "places": list(place_ids.new.items()),
        "items": list(item_ids.new.items()),
        "links": [(key, link.id) for key, link in new_links],
        "changes": new_changes,
    }
    await imports.add_batch(
        [(kind, key, i) for kind, rows in keyed.items() for key, i in rows], now
    )
    await uow.commit()
    added = {k: len(keyed[k]) for k in KINDS}
    totals = {
        "items": len(items),
        "links": len(links),
        "parties": len(parties),
        "places": len(places),
        "changes": len(changes),
    }
    return ImportResult(
        added=added,
        unchanged={k: totals[k] - added[k] for k in KINDS},
        refs={key: format_ref(by_id[item_ids.must(key)].ref) for key in items},
    )
