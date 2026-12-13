"""Held changes and undo: the human gate for agent writes.

A held change waits in the change log (state ``held``) until the person its token acts
for settles it: applied, it takes effect as that person's change; refused, nothing
changes. Either way it moves to ``settled``, with who settled it, when, and how. A
deploy or restart loses nothing, since the change log is the store.

An agent's applied changes reach a person as writes (``by_write``): what one agent
write did to one item is one change, to review and to undo. A write that made its item
as Proposed reaches the person as a proposal instead (``proposes``). The item's owner
(either person when no one owns it) undoes a write in one step: an item the agent made drops, as
an owner's No drops a Proposed one; any other write gets back the values it replaced;
a capture it filed goes back to its person's Captured list, as it does on that
person's No to a Proposed item (``reopen_capture``). When anything the write set
changed since, Undo writes nothing, and the review shows both values instead of Undo.
Each undo is a change of its own that names the one it reverses; the write's changes
move to ``undone``, and undone writes are counted per token.

A person's filing or dismissal of a capture undoes the same way, from the Captured
section, by either person (``check_capture_actor``): the capture opens again, and an
item the filing made drops.
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from datetime import date
from typing import Final, cast
from uuid import UUID

from attrs import define, evolve, fields_dict

from src.application.use_cases._shared.entity_lookup import require_by_id
from src.application.use_cases._shared.tracker_writes import (
    CAPTURE_NOT_YOURS,
    CAPTURES,
    DATES,
    ITEMS,
    ChangeRecorder,
    WriteContext,
    apply_item_changes,
    as_text,
    field_value,
    require_item_for_update,
    require_open,
)
from src.application.use_cases.work.items import (
    apply_move,
    capture_context,
    merge_items,
    move_item,
    reopen_capture,
    reviews,
    unmerge,
)
from src.application.use_cases.work.links import SetDateCommand, set_date
from src.domain.entities.work import (
    DATE_KINDS,
    ITEM_TYPES,
    TrackerChange,
    WorkCapture,
    WorkItem,
    by_write,
    format_ref,
    makes_record,
    proposes,
)
from src.domain.exceptions import ForbiddenError, ValidationError
from src.domain.literals import parse_literal
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol

_DATE_FIELDS: Final = frozenset({"asked_on", "expect_by", "target", "firm_due"})
_INT_FIELDS: Final = frozenset({"lead_time_days", "position"})
# An item's fields in the order the item declares them, then its capture.
_FIELD_ORDER: Final = (*fields_dict(WorkItem), "capture", "former_ids")
# Changes an undo of the write does not set back: a filing reopens its capture, and
# former IDs move back only with the unmerge of the item merged in.
_NOT_RESTORED: Final = frozenset({"capture", "former_ids"})


def parse_field(field: str, text: str | None) -> object:
    """A change log value back as the item field's own type."""
    if text is None:
        return None
    if field in _DATE_FIELDS:
        return date.fromisoformat(text)
    if field in _INT_FIELDS:
        return int(text)
    if field.endswith("_id"):
        return UUID(text)
    return text


async def _change(uow: UnitOfWorkProtocol, change_id: UUID) -> TrackerChange:
    return await require_by_id(uow.tracker_changes.get_by_id, change_id, "Change")


def _settler(ctx: WriteContext, change: TrackerChange) -> UUID:
    person = ctx.actor.person_id
    if ctx.actor.kind != "person" or person is None:
        raise ForbiddenError("A person settles a held change")
    if change.for_person_id is not None and change.for_person_id != person:
        raise ForbiddenError("This change is held for the other person")
    return person


async def _apply_value(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    change: TrackerChange,
    group: tuple[TrackerChange, ...],
) -> None:
    """Apply a held change's value as the settling person, through the usual rules."""
    item_id, field, text = change.record_id, change.field, change.new_value
    if change.record_table == DATES:
        await set_date(
            uow,
            SetDateCommand(
                item_id=item_id,
                kind=parse_literal(field, DATE_KINDS, "date kind"),
                value=date.fromisoformat(text) if text else None,
                source=change.source or "",
                ctx=ctx,
            ),
        )
        return
    value = parse_field(field, text)
    if field in _MOVE_FIELDS:
        item = await uow.work_items.get_by_id(item_id)
        assert item is not None  # ruff: ignore[assert] (held changes name existing items)
        moved = {c.field: c.new_value for c in group}
        await move_item(
            uow,
            ctx,
            item_id,
            parse_literal(moved.get("type") or item.type, ITEM_TYPES, "type"),
            cast(UUID | None, parse_field("parent_id", moved["parent_id"]))
            if "parent_id" in moved
            else item.parent_id,
        )
        return
    if field == "merged_into_id":
        await merge_items(uow, ctx, item_id, cast(UUID, value))
        return
    recorder = ChangeRecorder.start(ctx)
    item = await require_item_for_update(uow, item_id)
    await apply_item_changes(uow, recorder, item, {field: value}, {})
    await recorder.save(uow)
    await uow.commit()


async def settle_change(
    uow: UnitOfWorkProtocol, ctx: WriteContext, change_id: UUID, apply: bool
) -> TrackerChange:
    """Apply or refuse a held change, as the person it is held for."""
    require_open(ctx)
    change = await _change(uow, change_id)
    if change.state != "held":
        raise ValidationError("Only a held change is settled")
    person = _settler(ctx, change)
    group = await _held_with(uow, change)
    if apply:
        await _apply_value(uow, ctx, change, group)
    settled = [
        evolve(
            c,
            state="settled",
            settled_by_person_id=person,
            settled_at=ctx.at,
            settled_outcome="applied" if apply else "refused",
        )
        for c in group
    ]
    for c in settled:
        await uow.tracker_changes.save(c)
    await uow.commit()
    return next(c for c in settled if c.id == change.id)


# A held move: its type and parent are held together and settle as one.
_MOVE_FIELDS: Final = frozenset({"type", "parent_id"})


async def _held_with(
    uow: UnitOfWorkProtocol, change: TrackerChange
) -> tuple[TrackerChange, ...]:
    """The held change, with the other half of a held move made in the same write."""
    if change.field not in _MOVE_FIELDS:
        return (change,)
    return tuple(
        c
        for c in await uow.tracker_changes.list_for_records([change.record_id])
        if c.state == "held"
        and c.field in _MOVE_FIELDS
        and (c.at, c.actor_kind, c.token_name)
        == (change.at, change.actor_kind, change.token_name)
    )


@define(frozen=True, slots=True)
class Moved:
    """A field an agent's write set that holds another value now."""

    field: str
    agent_value: str | None
    current_value: str | None


@define(frozen=True, slots=True)
class AgentWrite:
    """One agent write to an item, which its reviewer sees as one change.

    ``changes`` are the write's applied changes to the item; ``made`` says the write
    made the item. ``moved`` names what changed since: Undo is offered only when
    nothing did.
    """

    changes: tuple[TrackerChange, ...]
    made: bool
    moved: tuple[Moved, ...]


@define(frozen=True, slots=True)
class _Undo:
    """What undoing a write writes: each field's change with the value that comes
    back, and the capture the write filed. Nothing is written when ``moved`` is set."""

    restore: Mapping[str, tuple[TrackerChange, object]]
    filed: tuple[TrackerChange, WorkCapture] | None
    moved: tuple[Moved, ...]


def _restore(
    write: tuple[TrackerChange, ...],
) -> dict[str, tuple[TrackerChange, object]]:
    """Each field undo writes, with its change and the value that comes back."""
    if makes_record(write):
        made = next(c for c in write if c.field == "status")
        return {"status": (made, "dropped")}
    # Newest first: a field the write changed twice keeps its newest change, to check
    # against the item, and gets back the value its oldest change replaced.
    restore: dict[str, tuple[TrackerChange, object]] = {}
    for c in write:
        if c.field not in _NOT_RESTORED:
            newest = restore[c.field][0] if c.field in restore else c
            restore[c.field] = (newest, parse_field(c.field, c.old_value))
    return restore


async def _undo_of(
    uow: UnitOfWorkProtocol, write: tuple[TrackerChange, ...], item: WorkItem
) -> _Undo:
    """Plan the undo of a write to the item. A made item drops, as an owner's No
    drops a Proposed one; any other write gets back the values it replaced. A capture
    the write filed goes back to its person's Captured list."""
    restore = _restore(write)
    moved = [
        Moved(f, c.new_value, now)
        for f, (c, _) in restore.items()
        if (now := as_text(field_value(item, f))) != c.new_value
    ]
    filing = next((c for c in write if c.field == "capture"), None)
    filed = None
    if filing is not None:
        if filing.value_read is None:
            raise ValidationError("This filing names no capture")
        capture = await require_by_id(
            uow.captures.get_by_id, UUID(filing.value_read), "Capture"
        )
        filed = (filing, capture)
        if capture.filed_item_id != item.id:
            moved.append(Moved("capture", filing.new_value, None))
    return _Undo(restore, filed, tuple(moved))


async def _apply_undo(
    uow: UnitOfWorkProtocol, recorder: ChangeRecorder, item: WorkItem, undo: _Undo
) -> bool:
    """Write the planned undo: False, and nothing written, when anything moved since."""
    if undo.moved:
        return False
    values = {f: value for f, (_, value) in undo.restore.items()}
    reverses = {f: c.id for f, (c, _) in undo.restore.items()}
    if values.keys() & {"type", "parent_id"}:
        item_type = values.pop("type", item.type)
        await apply_move(
            uow,
            recorder,
            item,
            parse_literal(str(item_type), ITEM_TYPES, "type"),
            cast(UUID | None, values.pop("parent_id", item.parent_id)),
            also=values,
            reverses=reverses,
        )
    elif values:
        await apply_item_changes(uow, recorder, item, values, {}, reverses)
    if undo.filed is not None:
        filing, capture = undo.filed
        await uow.captures.save(reopen_capture(recorder, item, filing, capture))
    return True


def _applied_on_items(changes: list[TrackerChange]) -> list[TrackerChange]:
    return [c for c in changes if c.state == "applied" and c.record_table == ITEMS]


async def undo_change(
    uow: UnitOfWorkProtocol, ctx: WriteContext, change_id: UUID
) -> bool:
    """Undo the write that made the change, as one change: False, and nothing written,
    when anything it set changed since. An agent's write: only the item's owner undoes
    it; the capture's person may also undo a write that only filed her capture. A
    person's filing or dismissal of a capture (the change on the capture): as
    ``check_capture_actor`` allows."""
    require_open(ctx)
    if ctx.actor.kind != "person":
        raise ForbiddenError("A person undoes a change")
    change = await _change(uow, change_id)
    if change.record_table == CAPTURES and change.actor_kind == "person":
        return await _undo_handling(uow, ctx, change)
    recorder = ChangeRecorder.start(ctx)
    if change.actor_kind != "agent" or change.state != "applied":
        raise ValidationError("Only an agent's applied change can be undone")
    if change.record_table != ITEMS:
        raise ValidationError("Only a change to an item's field can be undone here")
    item = await require_item_for_update(uow, change.record_id)
    items = {i.id: i for i in await uow.work_items.list_all()}
    write = await _write_of(uow, item, change)
    undo = await _undo_of(uow, write, item)
    person = ctx.actor.person_id
    only_filed = undo.filed[1] if undo.filed and not undo.restore else None
    if not reviews(person, item, items) and (
        only_filed is None or only_filed.person_id != person
    ):
        raise ForbiddenError(
            "The item's owner undoes an agent's change on it"
            if only_filed is None
            else f"{CAPTURE_NOT_YOURS}, filed onto an item you do not own"
        )
    # The kept item's former-ID change stays applied: it undoes with the unmerge of
    # the item merged into it, which finds it by that state.
    undone = [c for c in write if c.field != "former_ids"]
    if any(c.field == "merged_into_id" for c in write):
        formers = await _merge_formers(uow, item, write)
        unmerged = (
            None if undo.moved else await unmerge(uow, recorder, item, write, formers)
        )
        if unmerged is None:
            return False
        rest = _Undo(
            {f: r for f, r in undo.restore.items() if f not in _MERGE_FIELDS},
            None,
            (),
        )
        await _apply_undo(uow, recorder, unmerged, rest)
        undone += [formers] if formers else []
    elif not await _apply_undo(uow, recorder, item, undo):
        return False
    await recorder.save(uow)
    for c in undone:
        await uow.tracker_changes.save(evolve(c, state="undone"))
    await uow.commit()
    return True


# The fields a merge sets on the item it absorbs; ``unmerge`` undoes them.
_MERGE_FIELDS: Final = frozenset({"status", "merged_into_id"})


async def _merge_formers(
    uow: UnitOfWorkProtocol, absorbed: WorkItem, merge: tuple[TrackerChange, ...]
) -> TrackerChange | None:
    """The survivor's change that took the absorbed item's former IDs in the merge."""
    into = next(c for c in merge if c.field == "merged_into_id")
    ref = format_ref(absorbed.ref)
    return next(
        (
            c
            for c in await uow.tracker_changes.list_for_records([
                UUID(into.new_value or "")
            ])
            if c.field == "former_ids"
            and c.state == "applied"
            and (c.at, c.actor_kind, c.token_name)
            == (into.at, into.actor_kind, into.token_name)
            and (c.new_value or "").split("\n")[0] == ref
        ),
        None,
    )


async def _write_of(
    uow: UnitOfWorkProtocol, item: WorkItem, change: TrackerChange
) -> tuple[TrackerChange, ...]:
    """The applied changes to the item that one write made with the change."""
    return next(
        w
        for w in by_write(
            _applied_on_items(await uow.tracker_changes.list_for_records([item.id]))
        )
        if (w[0].at, w[0].actor_kind, w[0].person_id, w[0].token_name)
        == (change.at, change.actor_kind, change.person_id, change.token_name)
    )


async def _undo_handling(
    uow: UnitOfWorkProtocol, ctx: WriteContext, change: TrackerChange
) -> bool:
    """Undo a person's filing or dismissal of a capture: the capture opens again, and
    an item the filing made drops. Refuse a change that no longer stands."""
    capture = await require_by_id(uow.captures.get_by_id, change.record_id, "Capture")
    recorder = ChangeRecorder.start(
        capture_context(ctx, capture, await uow.persons.get_by_id(capture.person_id))
    )
    if (
        capture.is_open
        or handling(await uow.tracker_changes.list_for_records([capture.id])) != change
    ):
        raise ValidationError("This capture was reopened since: nothing to undo")
    if capture.filed_item_id is None:
        recorder.record(
            CAPTURES,
            capture.id,
            "dismissed",
            capture.dismissed_reason,
            None,
            reverses=change.id,
        )
        await uow.captures.save(evolve(capture, dismissed_reason=None))
    else:
        item = await require_item_for_update(uow, capture.filed_item_id)
        write = await _write_of(uow, item, change)
        if not await _apply_undo(uow, recorder, item, await _undo_of(uow, write, item)):
            return False
    await recorder.save(uow)
    await uow.commit()
    return True


def handling(changes: Iterable[TrackerChange]) -> TrackerChange | None:
    """The change that filed or dismissed a capture, from the capture's changes newest
    first; None for a capture never filed or dismissed."""
    return next(
        (
            c
            for c in changes
            if c.record_table == CAPTURES
            and c.field in {"filed_as", "dismissed"}
            and c.new_value is not None
        ),
        None,
    )


async def held_for(uow: UnitOfWorkProtocol, person_id: UUID) -> list[TrackerChange]:
    """Changes held for this person, newest first."""
    return [
        c
        for c in await uow.tracker_changes.list_by_state("held")
        if c.for_person_id in {person_id, None}
    ]


async def agent_changes_for(
    uow: UnitOfWorkProtocol, person_id: UUID
) -> list[AgentWrite]:
    """Agent writes applied to items this person reviews, newest first, each one
    change (``by_write``) with its fields in the item's order. A write that made its
    item as Proposed is a proposal, not an agent change (``proposes``)."""
    items = {i.id: i for i in await uow.work_items.list_all()}
    changes = [
        c
        for c in _applied_on_items(await uow.tracker_changes.list_by_actor("agent"))
        if c.record_id in items and reviews(person_id, items[c.record_id], items)
    ]
    return [
        AgentWrite(
            tuple(sorted(write, key=lambda c: _FIELD_ORDER.index(c.field))),
            makes_record(write),
            (await _undo_of(uow, write, items[write[0].record_id])).moved,
        )
        for write in by_write(changes)
        if not proposes(write) and any(c.field != "former_ids" for c in write)
    ]


async def undo_counts(uow: UnitOfWorkProtocol) -> dict[str, int]:
    """Undone agent writes per token name."""
    writes = by_write(await uow.tracker_changes.list_by_state("undone"))
    return dict(Counter(w[0].token_name or "?" for w in writes))
