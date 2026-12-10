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
"""

from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, date, datetime, time
import hashlib
from typing import Final
from uuid import UUID, uuid4

from attrs import define

from src.application.use_cases._shared.tracker_writes import (
    DATES,
    ITEM_PLACES,
    ITEMS,
    LINKS,
    PARTIES,
    PLACES,
    ChangeRecorder,
    WriteContext,
    new_date,
)
from src.domain.entities.work import (
    DateKind,
    ItemPlace,
    ItemStatus,
    ItemType,
    Party,
    PartyKind,
    Pick,
    Place,
    SharedWith,
    WorkItem,
    WorkLink,
    format_ref,
)
from src.domain.exceptions import LoopError, ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.work_graph import GraphItem, GraphLink, find_loop

IMPORTED: Final = "Imported from the previous tracker"
KINDS: Final = ("items", "links", "parties", "places", "changes")


@define(frozen=True, slots=True, kw_only=True)
class ImportParty:
    key: str
    name: str
    kind: PartyKind
    other_names: tuple[str, ...] = ()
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
    other_names: tuple[str, ...] = ()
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
    former_ids: tuple[str, ...] = ()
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
    places: tuple[str, ...] = ()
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


def at_start_of(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=UTC)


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

    def get(self, key: str | None) -> UUID | None:
        if key is None:
            return None
        found = self.new.get(key) or self.held.get(key)
        if found is None:
            raise ValidationError(f"Unknown {self._what} key {key}")
        return found

    def must(self, key: str) -> UUID:
        found = self.get(key)
        assert found is not None  # ruff: ignore[assert] (get returns an id for a given key)
        return found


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


@define(frozen=True, slots=True)
class ImportBatchCommand:
    batch: ImportBatch
    ctx: WriteContext


async def _add_parties(
    uow: UnitOfWorkProtocol,
    rec: ChangeRecorder,
    parties: Mapping[str, ImportParty],
    ids: _Ids,
    now: datetime,
) -> int:
    for key, p in parties.items():
        if key not in ids.new:
            continue
        try:
            party = Party(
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
        except ValueError as e:
            raise ValidationError(f"Party {key}: {e}") from e
        await uow.parties.save(party)
        await uow.tracker_imports.add("parties", key, party.id, now)
        rec.record_entity(PARTIES, None, party, party.id)
    return len(ids.new)


async def _add_places(
    uow: UnitOfWorkProtocol,
    rec: ChangeRecorder,
    places: Mapping[str, ImportPlace],
    ids: _Ids,
    now: datetime,
) -> int:
    for key, pl in places.items():
        if key not in ids.new:
            continue
        try:
            place = Place(
                id=ids.new[key],
                name=pl.name,
                other_names=pl.other_names,
                part_of_id=ids.get(pl.part_of),
                area_key=pl.area_key,
            )
        except ValueError as e:
            raise ValidationError(f"Place {key}: {e}") from e
        await uow.places.save(place)
        await uow.tracker_imports.add("places", key, place.id, now)
        rec.record_entity(PLACES, None, place, place.id)
    return len(ids.new)


def _build_item(
    it: ImportItem, item_id: UUID, ref: int, items: _Ids, parties: _Ids, now: datetime
) -> WorkItem:
    try:
        return WorkItem(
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
    except ValueError as e:
        raise ValidationError(f"Item {it.key}: {e}") from e


def _check_item(key: str, item: WorkItem, every: Mapping[UUID, WorkItem]) -> None:
    """The rules a constraint cannot state: an option under a decision, a decided
    decision's choice, and a fallback among its own options."""
    parent = every.get(item.parent_id) if item.parent_id else None
    if item.type == "option" and (parent is None or parent.type != "decision"):
        raise ValidationError(f"Item {key}: an option sits under a decision")
    if item.type == "decision" and item.status in {"decided", "final"}:
        chosen = [
            o
            for o in every.values()
            if o.parent_id == item.id and o.type == "option" and o.status == "decided"
        ]
        if not chosen and not (item.outcome or "").strip():
            raise ValidationError(f"Item {key}: a decided decision names its choice")
    if item.fallback_option_id is not None:
        fallback = every.get(item.fallback_option_id)
        if fallback is None or fallback.parent_id != item.id:
            raise ValidationError(f"Item {key}: the fallback is one of its own options")


@define(slots=True)
class ImportBatchUseCase:
    async def execute(  # ruff: ignore[too-many-branches, too-many-locals, too-many-statements]
        self, command: ImportBatchCommand, uow: UnitOfWorkProtocol
    ) -> ImportResult:
        batch, ctx = command.batch, command.ctx
        if ctx.actor.kind != "import":
            raise ValidationError("Only the importer imports")
        rec = ChangeRecorder.start(ctx)
        parties = _unique(batch.parties, lambda r: r.key, "parties")
        places = _unique(batch.places, lambda r: r.key, "places")
        items = _unique(batch.items, lambda r: r.key, "items")
        links = _unique(batch.links, lambda r: r.stable_key, "links")
        changes = _unique(batch.changes, lambda r: r.stable_key, "changes")
        added: dict[str, int] = dict.fromkeys(KINDS, 0)
        now = ctx.when
        async with uow:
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
            item_ids = _Ids(
                await imports.find("items", sorted(item_keys)), list(items), "item"
            )
            new_items = {k: v for k, v in items.items() if k in item_ids.new}
            formers = [f for i in new_items.values() for f in i.former_ids]
            if len(formers) != len(set(formers)):
                raise ValidationError("A former ID appears twice in the batch")
            for former in formers:
                if await uow.former_ids.item_for(former) is not None:
                    raise ValidationError(f"Former ID {former} is already in use")

            added["parties"] = await _add_parties(uow, rec, parties, party_ids, now)
            added["places"] = await _add_places(uow, rec, places, place_ids, now)

            built = {
                key: _build_item(
                    it,
                    item_ids.new[key],
                    await uow.work_items.next_ref(),
                    item_ids,
                    party_ids,
                    now,
                )
                for key, it in new_items.items()
            }
            held = await uow.work_items.get_by_ids(list(item_ids.held.values()))
            every = {i.id: i for i in [*held, *built.values()]}
            for key, item in built.items():
                _check_item(key, item, every)
                await uow.work_items.save(item)
                await imports.add("items", key, item.id, now)
                rec.record(ITEMS, item.id, "ref", None, format_ref(item.ref))
                rec.record_entity(ITEMS, None, item, item.id)
                for former in new_items[key].former_ids:
                    await uow.former_ids.add(former, item.id)
                if new_items[key].former_ids:
                    rec.record(
                        ITEMS, item.id, "former_ids", None, new_items[key].former_ids
                    )
            added["items"] = len(built)

            await uow.work_items.lock_graph()
            active = await uow.work_links.list_active()
            held_links = await imports.find("links", list(links))
            plan = [
                (key, item_ids.must(link.item), item_ids.must(link.blocker))
                for key, link in links.items()
                if key not in held_links
            ]
            plan = [
                (k, i, b)
                for k, i, b in plan
                if not any(x.item_id == i and x.blocker_id == b for x in active)
            ]
            all_items = await uow.work_items.list_all()
            loop = find_loop(
                [GraphItem(i.id, i.parent_id) for i in all_items],
                [
                    *(GraphLink(x.item_id, x.blocker_id) for x in active),
                    *(GraphLink(i, b) for _, i, b in plan),
                ],
            )
            refs_by_id = {i.id: format_ref(i.ref) for i in all_items}
            if loop:
                names = [refs_by_id[i] for i in loop if i in refs_by_id]
                raise LoopError(f"The batch would make a loop: {' -> '.join(names)}")
            await rec.save(uow)
            rec.changes.clear()
            for key, item_id, blocker_id in plan:
                change = rec.record(
                    LINKS, item_id, "blocked_by", None, refs_by_id[blocker_id]
                )
                await rec.save(uow)
                rec.changes.clear()
                link = WorkLink(
                    id=uuid4(),
                    item_id=item_id,
                    blocker_id=blocker_id,
                    added_change_id=change.id if change else None,
                    ended_change_id=None,
                )
                await uow.work_links.save(link)
                await imports.add("links", key, link.id, now)
            added["links"] = len(plan)

            for key, it in new_items.items():
                item_id = item_ids.new[key]
                for d in it.dates:
                    await uow.work_dates.save(
                        new_date(item_id, d.kind, d.value, d.source, d.confirmed_on)
                    )
                    rec.record(DATES, item_id, d.kind, None, d.value)
                for place_key in it.places:
                    place = ItemPlace(
                        id=uuid4(), item_id=item_id, place_id=place_ids.must(place_key)
                    )
                    await uow.work_item_places.save(place)
                    rec.record(
                        ITEM_PLACES, item_id, "place", None, places[place_key].name
                    )

            held_changes = await imports.find("changes", list(changes))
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
                    await imports.add("changes", key, change.id, now)
                    added["changes"] += 1
            await rec.save(uow)
            await uow.commit()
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
            refs={key: refs_by_id[item_ids.must(key)] for key in items},
        )
