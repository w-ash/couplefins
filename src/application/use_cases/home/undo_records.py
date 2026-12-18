"""Undo of an agent's changes that are not an item's fields: an item's dates, blockers,
and places, and parties, places, and phases.

Each undoes in one step, through the write a person would make: a date comes back
with its source, a blocker or a place the agent added ends (one it ended comes back),
and a party's, place's, or phase's fields get back the values the write replaced.
Nothing is written when what the write set changed since. A party, place, or phase the
agent added has no undo: nothing is deleted (rule 7).
"""

from datetime import date
from typing import Final
from uuid import UUID

from attrs import evolve

from src.application.use_cases._shared.home_writes import (
    BLOCKER,
    ITEM_DATE,
    ITEM_PLACE,
    PARTY,
    PHASE,
    PLACE,
    WriteContext,
    as_text,
)
from src.application.use_cases.home.blockers import add_blocker, end_blocker
from src.application.use_cases.home.item_dates import SetDateCommand, set_date
from src.application.use_cases.home.item_places import add_item_place, end_item_place
from src.application.use_cases.home.reads import find_item
from src.application.use_cases.home.records import (
    update_party,
    update_phase,
    update_place,
)
from src.domain.entities.home import (
    DATE_KINDS,
    Change,
    DateKind,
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


async def _record_now(
    uow: UnitOfWorkProtocol, record_kind: str, record_id: UUID
) -> object:
    read = {
        PARTY: uow.parties.get_by_id,
        PLACE: uow.places.get_by_id,
        PHASE: uow.phases.get_by_id,
    }[record_kind]
    return await read(record_id)


async def _active_blocker_id(
    uow: UnitOfWorkProtocol, item_id: UUID, ref: str
) -> UUID | None:
    """The active blocker by which the item named by ``ref`` blocks the item, if any."""
    blocker = await find_item(uow, ref)
    return next(
        (
            x.id
            for x in await uow.item_blockers.list_active()
            if x.item_id == item_id and x.blocker_id == blocker.id
        ),
        None,
    )


async def _place_id(uow: UnitOfWorkProtocol, name: str) -> UUID | None:
    """The place a change named, by its name or other names then; None when no place
    holds that name now (renamed since)."""
    return next(
        (p.id for p in await uow.places.list_all() if fold_name(name) in names_of(p)),
        None,
    )


async def _changed_place(uow: UnitOfWorkProtocol, change: Change) -> UUID | None:
    """The place an item-place change named: the record it ended, for an end; the place
    that holds its name, for an add (None when the name has moved since)."""
    if change.new_value is None:
        ended = await uow.item_places.ended_by(change.id)
        return ended.place_id if ended else None
    return await _place_id(uow, change.new_value)


async def _at_place(
    uow: UnitOfWorkProtocol, item_id: UUID, place_id: UUID | None
) -> bool:
    return place_id is not None and any(
        p.item_id == item_id and p.place_id == place_id
        for p in await uow.item_places.list_active()
    )


async def moved_since(
    uow: UnitOfWorkProtocol, write: tuple[Change, ...]
) -> list[tuple[str, str | None, str | None]]:
    """What the write set that holds another value now: (field, the agent's value, the
    value now). Empty when its undo can run."""
    first = write[0]
    record_kind, record_id = first.record_kind, first.record_id
    moved: list[tuple[str, str | None, str | None]] = []
    # Newest first: a field one write changed twice is checked by its newest change.
    newest = {c.field: c for c in reversed(write)}
    for c in newest.values():
        if record_kind == ITEM_DATE:
            kind, _, part = c.field.partition("_")
            found = await uow.item_dates.get_for(
                record_id, parse_literal(kind, DATE_KINDS, "date kind")
            )
            now = (
                as_text(found.value if found else None)
                if not part
                else (found.source if found else None)
            )
        elif record_kind == BLOCKER:
            ref = c.new_value or c.old_value or ""
            active = await _active_blocker_id(uow, record_id, ref) is not None
            now = ref if active else None
        elif record_kind == ITEM_PLACE:
            place_id = await _changed_place(uow, c)
            here = await _at_place(uow, record_id, place_id)
            # A place renamed or gone since reads as moved: its undo would not find it.
            now = c.new_value if place_id is not None and here else None
            if place_id is None:
                now = "renamed or gone since"
        elif record_kind in RECORDS:
            record = await _record_now(uow, record_kind, record_id)
            now = as_text(getattr(record, c.field, None))
        else:
            continue
        if now != c.new_value:
            moved.append((c.field, c.new_value, now))
    return moved


async def undo_write(
    uow: UnitOfWorkProtocol, ctx: WriteContext, write: tuple[Change, ...]
) -> bool:
    """Undo the write as the person in ``ctx``, each part through its own write, then
    mark its changes undone. False, and nothing written, when anything moved since or
    the write added a record."""
    if adds_record(write) or await moved_since(uow, write):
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
        await _undo_blocker(uow, ctx, record_id, by_field["blocked_by"])
    elif record_kind == ITEM_PLACE:
        await _undo_place(uow, ctx, record_id, by_field["place"])
    else:
        values = {c.field: _record_value(c.field, c.old_value) for c in write}
        update = {PARTY: update_party, PLACE: update_place, PHASE: update_phase}
        await update[record_kind](uow, ctx, record_id, values)
    await _name_reversed(uow, ctx, write)
    for c in write:
        await uow.changes.save(evolve(c, state="undone"))
    await uow.commit()
    return True


async def _name_reversed(
    uow: UnitOfWorkProtocol, ctx: WriteContext, write: tuple[Change, ...]
) -> None:
    """Mark each change the undo just recorded with the agent change it reverses, by
    field, as an item's undo does."""
    first = write[0]
    agents = {c.field: c.id for c in write}
    for c in await uow.changes.list_for_records([first.record_id]):
        if (
            c.at == ctx.at
            and c.record_kind == first.record_kind
            and c.reverses_change_id is None
            and c.field in agents
        ):
            await uow.changes.save(evolve(c, reverses_change_id=agents[c.field]))


def _kind_of(field: str) -> DateKind:
    """The date kind a date change's field names (``start`` or ``start_source``)."""
    return parse_literal(field.partition("_")[0], DATE_KINDS, "date kind")


def _as_date(text: str | None) -> date | None:
    return date.fromisoformat(text) if text else None


async def _undo_blocker(
    uow: UnitOfWorkProtocol, ctx: WriteContext, item_id: UUID, change: Change
) -> None:
    """End a blocker the agent added, or bring back one it ended."""
    if change.new_value is not None:
        active = await _active_blocker_id(uow, item_id, change.new_value)
        if active is not None:
            await end_blocker(uow, ctx, active)
        return
    blocker = await find_item(uow, change.old_value or "")
    await add_blocker(uow, ctx, item_id, blocker.id)


async def _undo_place(
    uow: UnitOfWorkProtocol, ctx: WriteContext, item_id: UUID, change: Change
) -> None:
    """End a place the agent put the item at, or bring back one it ended."""
    place_id = await _changed_place(uow, change)
    if place_id is None:
        return
    if change.new_value is not None:
        await end_item_place(uow, ctx, item_id, place_id)
    else:
        await add_item_place(uow, ctx, item_id, place_id)
