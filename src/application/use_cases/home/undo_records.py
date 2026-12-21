"""Undo of changes that are not an item's fields: an item's dates, blockers, and places,
and parties, places, and phases. An agent's write and a person's undo alike.

Each undoes in one step, through the write a person would make: a date comes back
with its source, a blocker or a place the write added ends (one it ended comes back),
and a party's, place's, or phase's fields get back the values the write replaced.
A party merge undoes whole, from any part of it (``undo_merge``).
Nothing is written when what the write set changed since. A party, place, or phase the
write added has no undo: nothing is deleted (rule 7).
"""

from collections.abc import Mapping
from datetime import date, datetime
from typing import Final
from uuid import UUID

from attrs import evolve

from src.application.use_cases._shared.command_validators import as_validation_error
from src.application.use_cases._shared.home_writes import (
    BLOCKER,
    ITEM,
    ITEM_DATE,
    ITEM_PARTY_FIELDS,
    ITEM_PLACE,
    PARTY,
    PARTY_PARTY_FIELDS,
    PHASE,
    PLACE,
    ChangeRecorder,
    WriteContext,
    as_text,
    field_value,
    patched,
    require_item_for_update,
    standing_party,
)
from src.application.use_cases.home.blockers import add_blocker, end_blocker
from src.application.use_cases.home.item_dates import SetDateCommand, set_date
from src.application.use_cases.home.item_places import add_item_place, end_item_place
from src.application.use_cases.home.reads import HomeRead, find_item
from src.application.use_cases.home.records import (
    update_party,
    update_phase,
    update_place,
)
from src.domain.entities.home import (
    DATE_KINDS,
    Blocker,
    Change,
    DateKind,
    Item,
    ItemDate,
    ItemPlace,
    Place,
    by_write,
    check_not_inside_itself,
    fold_name,
    names_of,
)
from src.domain.literals import parse_literal
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol

# The kinds of an item's own records: a change names the item as its record.
ON_ITEM: Final = frozenset({ITEM_DATE, BLOCKER, ITEM_PLACE})
# The kinds of records no one owns: either person reviews a change to one.
RECORDS: Final = frozenset({PARTY, PLACE, PHASE})


def adds_record(write: tuple[Change, ...]) -> bool:
    """Whether the write added a party, place, or phase: it gave it its first name."""
    return write[0].record_kind in RECORDS and any(
        c.field == "name" and c.old_value is None for c in write
    )


def _record_value(field: str, text: str | None) -> object:
    """A change log value back as the record field's own type."""
    if text is None:
        return None
    if field.endswith("_id"):
        return UUID(text)
    if field == "other_names":
        return tuple(text.split("\n")) if text else ()
    if field == "position":
        return int(text)
    if field in {"starts_on", "ends_on"}:
        return date.fromisoformat(text)
    return text


class RecordsNow:
    """What the records hold now, for ``moved_since``; build one per read. Each kind
    is read once, on first use. A ``batch`` for a review of many writes reads every
    date, party, place, and phase at once; else each is read when a write names it."""

    def __init__(self, uow: UnitOfWorkProtocol, *, batch: bool = False) -> None:
        self.uow = uow
        self.batch = batch
        self._dates: dict[tuple[UUID, DateKind], ItemDate] | None = None
        self._blockers: list[Blocker] | None = None
        self._places: list[Place] | None = None
        self._item_places: list[ItemPlace] | None = None
        self._records: dict[tuple[str, UUID], object] | None = None

    @classmethod
    def of_read(cls, uow: UnitOfWorkProtocol, read: HomeRead) -> RecordsNow:
        """What a home read holds now, read once."""
        now = cls(uow, batch=True)
        now._dates = {(d.item_id, d.kind): d for d in read.dates}
        now._blockers = list(read.blockers)
        now._places = list(read.places.values())
        now._item_places = list(read.item_places)
        now._records = {
            (kind, r.id): r
            for kind, found in (
                (PARTY, read.parties.values()),
                (PLACE, read.places.values()),
                (PHASE, read.phases),
            )
            for r in found
        }
        return now

    async def date(self, item_id: UUID, kind: DateKind) -> ItemDate | None:
        if not self.batch:
            return await self.uow.item_dates.get_for(item_id, kind)
        if self._dates is None:
            found = await self.uow.item_dates.list_all()
            self._dates = {(d.item_id, d.kind): d for d in found}
        return self._dates.get((item_id, kind))

    async def blockers(self) -> list[Blocker]:
        """The active blockers."""
        if self._blockers is None:
            self._blockers = await self.uow.item_blockers.list_active()
        return self._blockers

    async def places(self) -> list[Place]:
        if self._places is None:
            self._places = await self.uow.places.list_all()
        return self._places

    async def item_places(self) -> list[ItemPlace]:
        """The items' active places."""
        if self._item_places is None:
            self._item_places = await self.uow.item_places.list_active()
        return self._item_places

    async def record(self, record_kind: str, record_id: UUID) -> object:
        """A party, place, or phase."""
        if not self.batch:
            read = {
                PARTY: self.uow.parties.get_by_id,
                PLACE: self.uow.places.get_by_id,
                PHASE: self.uow.phases.get_by_id,
            }[record_kind]
            return await read(record_id)
        if self._records is None:
            found = {
                PARTY: await self.uow.parties.list_all(),
                PLACE: await self.places(),
                PHASE: await self.uow.phases.list_all(),
            }
            self._records = {(k, r.id): r for k, rs in found.items() for r in rs}
        return self._records.get((record_kind, record_id))


async def _active_blocker_id(now: RecordsNow, item_id: UUID, ref: str) -> UUID | None:
    """The active blocker by which the item named by ``ref`` blocks the item, if any."""
    blocker = await find_item(now.uow, ref)
    return next(
        (
            x.id
            for x in await now.blockers()
            if x.item_id == item_id and x.blocker_id == blocker.id
        ),
        None,
    )


async def _place_id(now: RecordsNow, name: str) -> UUID | None:
    """The place a change named, by its name or other names then; None when no place
    holds that name now (renamed since)."""
    return next(
        (p.id for p in await now.places() if fold_name(name) in names_of(p)),
        None,
    )


async def _changed_place(now: RecordsNow, change: Change) -> UUID | None:
    """The place an item-place change named: the record it ended, for an end; the place
    that holds its name, for an add (None when the name has moved since)."""
    if change.new_value is None:
        ended = await now.uow.item_places.ended_by(change.id)
        return ended.place_id if ended else None
    return await _place_id(now, change.new_value)


async def _at_place(now: RecordsNow, item_id: UUID, place_id: UUID | None) -> bool:
    return place_id is not None and any(
        p.item_id == item_id and p.place_id == place_id for p in await now.item_places()
    )


async def _held_now(now: RecordsNow, c: Change) -> str | None:
    """The value now of what the change set, as the change log writes it."""
    record_kind, record_id = c.record_kind, c.record_id
    if record_kind == ITEM_DATE:
        kind, _, part = c.field.partition("_")
        found = await now.date(record_id, parse_literal(kind, DATE_KINDS, "date kind"))
        if part:
            return found.source if found else None
        return as_text(found.value if found else None)
    if record_kind == BLOCKER:
        ref = c.new_value or c.old_value or ""
        active = await _active_blocker_id(now, record_id, ref) is not None
        return ref if active else None
    if record_kind == ITEM_PLACE:
        place_id = await _changed_place(now, c)
        # A place renamed or gone since reads as moved: its undo would not find it.
        if place_id is None:
            return "renamed or gone since"
        return c.new_value if await _at_place(now, record_id, place_id) else None
    record = await now.record(record_kind, record_id)
    return as_text(getattr(record, c.field, None))


async def moved_since(
    uow: UnitOfWorkProtocol, write: tuple[Change, ...], now: RecordsNow | None = None
) -> list[tuple[str, str | None, str | None]]:
    """What the write set that holds another value now: (field, the write's value, the
    value now). Empty when its undo can run. A caller that checks many writes passes
    one ``RecordsNow`` for all of them."""
    if write[0].record_kind not in ON_ITEM | RECORDS:
        return []
    now = now or RecordsNow(uow)
    moved: list[tuple[str, str | None, str | None]] = []
    # Newest first: a field one write changed twice is checked by its newest change.
    newest = {c.field: c for c in reversed(write)}
    for c in newest.values():
        value = await _held_now(now, c)
        if value != c.new_value:
            moved.append((c.field, c.new_value, value))
    # A merged party changes no more: an older write to it no longer undoes.
    if write[0].record_kind == PARTY and "merged_into_id" not in newest:
        party = await now.record(PARTY, write[0].record_id)
        if (into := as_text(getattr(party, "merged_into_id", None))) is not None:
            moved.append(("merged_into_id", None, into))
    return moved


async def standing_values(
    uow: UnitOfWorkProtocol, record_id: UUID, values: Mapping[str, object]
) -> dict[str, object]:
    """The values an undo restores to the record, with the party that stands for a
    merged one; none where that is the record itself."""
    found = dict(values)
    for field in (*ITEM_PARTY_FIELDS, *PARTY_PARTY_FIELDS):
        if isinstance(party_id := found.get(field), UUID):
            party = await standing_party(uow, party_id)
            stands = party.id if party else party_id
            found[field] = None if stands == record_id else stands
    return found


async def undo_write(
    uow: UnitOfWorkProtocol, ctx: WriteContext, write: tuple[Change, ...]
) -> bool:
    """Undo the write as the person in ``ctx``, each part through its own write, then
    mark its changes undone. False, and nothing written, when anything moved since or
    the write added a record."""
    now = RecordsNow(uow)
    if adds_record(write) or await moved_since(uow, write, now):
        return False
    first = write[0]
    record_kind, record_id = first.record_kind, first.record_id
    by_field = {c.field: c for c in write}
    if record_kind == ITEM_DATE:
        kind = _kind_of(first.field)
        value, source = by_field.get(kind), by_field.get(f"{kind}_source")
        found = await uow.item_dates.get_for(record_id, kind)
        await set_date(
            uow,
            SetDateCommand(
                item_id=record_id,
                kind=kind,
                # A part the write left alone keeps its value now.
                value=_as_date(value.old_value)
                if value
                else (found.value if found else None),
                source=(source.old_value or "")
                if source
                else (found.source if found else ""),
                ctx=ctx,
            ),
        )
    elif record_kind == BLOCKER:
        await _undo_blocker(now, ctx, record_id, by_field["blocked_by"])
    elif record_kind == ITEM_PLACE:
        await _undo_place(now, ctx, record_id, by_field["place"])
    else:
        values = await standing_values(
            uow,
            record_id,
            {c.field: _record_value(c.field, c.old_value) for c in write},
        )
        update = {PARTY: update_party, PLACE: update_place, PHASE: update_phase}
        await update[record_kind](uow, ctx, record_id, values)
    await _name_reversed(uow, ctx, write)
    for c in write:
        await uow.changes.save(evolve(c, state="undone"))
    await uow.commit()
    return True


async def call_changes(
    uow: UnitOfWorkProtocol, actor_kind: str, at: datetime, token_name: str | None
) -> list[Change]:
    """Every change of one call, newest first, in every state. One call makes its
    changes at one time, under one token."""
    return [
        c
        for c in await uow.changes.list_by_actor_between(actor_kind, at, at)
        if c.token_name == token_name
    ]


async def merge_of(uow: UnitOfWorkProtocol, change: Change) -> tuple[Change, ...]:
    """Every applied change of the party merge that made the change; none when no party
    merge did."""
    if change.record_kind not in {ITEM, PARTY}:
        return ()
    made = tuple(
        c
        for c in await call_changes(
            uow, change.actor_kind, change.at, change.token_name
        )
        if c.state == "applied"
    )
    merges = any(c.record_kind == PARTY and c.field == "merged_into_id" for c in made)
    return made if merges else ()


async def undo_merge(
    uow: UnitOfWorkProtocol, ctx: WriteContext, merge: tuple[Change, ...]
) -> bool:
    """Undo a party merge whole: every field it set gets back the value it held, so the
    duplicate is a party again and what named it names it again. False, and nothing
    written, when any of those fields changed since or the kept party was merged on.
    """
    recorder = ChangeRecorder.start(ctx)
    into = next(c for c in merge if c.field == "merged_into_id")
    parties = {p.id: p for p in await uow.parties.list_all()}
    if parties[UUID(into.new_value or "")].merged_into_id is not None:
        return False
    # The duplicate last: its household person is free once the kept party is saved.
    writes = sorted(by_write(merge), key=lambda w: w[0].record_id == into.record_id)
    held = [
        await require_item_for_update(uow, w[0].record_id)
        if w[0].record_kind == ITEM
        else parties[w[0].record_id]
        for w in writes
    ]
    if any(
        as_text(field_value(record, c.field)) != c.new_value
        for write, record in zip(writes, held, strict=True)
        for c in write
    ):
        return False
    for write, record in zip(writes, held, strict=True):
        values = {c.field: _record_value(c.field, c.old_value) for c in write}
        if isinstance(record, Item):
            await uow.items.save(patched(record, values))
        else:
            parties[record.id] = await uow.parties.save(patched(record, values))
        for c in write:
            recorder.record(
                c.record_kind,
                c.record_id,
                c.field,
                c.new_value,
                c.old_value,
                reverses=c.id,
            )
    as_validation_error(
        check_not_inside_itself,
        into.record_id,
        {p.id: p.member_of_id for p in parties.values()},
        "party",
    )
    await recorder.save(uow)
    for c in merge:
        await uow.changes.save(evolve(c, state="undone"))
    await uow.commit()
    return True


async def _name_reversed(
    uow: UnitOfWorkProtocol, ctx: WriteContext, write: tuple[Change, ...]
) -> None:
    """Mark each change the undo just recorded with the change it reverses, by field, as
    an item's undo does."""
    first = write[0]
    reversed_ids = {c.field: c.id for c in write}
    for c in await uow.changes.list_for_records([first.record_id]):
        if (
            c.at == ctx.at
            and c.record_kind == first.record_kind
            and c.reverses_change_id is None
            and c.field in reversed_ids
        ):
            await uow.changes.save(evolve(c, reverses_change_id=reversed_ids[c.field]))


def _kind_of(field: str) -> DateKind:
    """The date kind a date change's field names (``start`` or ``start_source``)."""
    return parse_literal(field.partition("_")[0], DATE_KINDS, "date kind")


def _as_date(text: str | None) -> date | None:
    return date.fromisoformat(text) if text else None


async def _undo_blocker(
    now: RecordsNow, ctx: WriteContext, item_id: UUID, change: Change
) -> None:
    """End a blocker the write added, or bring back one it ended."""
    uow = now.uow
    if change.new_value is not None:
        active = await _active_blocker_id(now, item_id, change.new_value)
        if active is not None:
            await end_blocker(uow, ctx, active)
        return
    blocker = await find_item(uow, change.old_value or "")
    await add_blocker(uow, ctx, item_id, blocker.id)


async def _undo_place(
    now: RecordsNow, ctx: WriteContext, item_id: UUID, change: Change
) -> None:
    """End a place the write put the item at, or bring back one it ended."""
    uow = now.uow
    place_id = await _changed_place(now, change)
    if place_id is None:
        return
    if change.new_value is not None:
        await end_item_place(uow, ctx, item_id, place_id)
    else:
        await add_item_place(uow, ctx, item_id, place_id)
