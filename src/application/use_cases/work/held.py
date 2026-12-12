"""Held changes and undo: the human gate for agent writes.

A held change waits in the change log (state ``held``) until the person its token acts
for settles it: applied, it takes effect as that person's change; refused, nothing
changes. Either way it moves to ``settled``, with who settled it, when, and how. A
deploy or restart loses nothing, since the change log is the store.

An agent's change to an item a person owns can be undone in one step: when the agent's
value is still there, the value it replaced comes back; when someone changed the field
since, undo writes nothing and shows both. An item an agent made undoes to Dropped, and
a capture an agent filed goes back to its person's Captured list.
The undo is a change of its own that names the one it reverses, which moves to
``undone``; undos are counted per token.
"""

from collections import Counter
from datetime import date
from typing import Final, cast
from uuid import UUID

from attrs import define, evolve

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
from src.application.use_cases.work.items import merge_items, move_item
from src.application.use_cases.work.links import SetDateCommand, set_date
from src.domain.entities.work import (
    DATE_KINDS,
    ITEM_TYPES,
    TrackerChange,
    WorkItem,
    format_ref,
    owner_of,
)
from src.domain.exceptions import ForbiddenError, ValidationError
from src.domain.literals import parse_literal
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol

_DATE_FIELDS: Final = frozenset({"asked_on", "expect_by", "target", "firm_due"})
_INT_FIELDS: Final = frozenset({"lead_time_days"})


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
    uow: UnitOfWorkProtocol, ctx: WriteContext, change: TrackerChange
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
    if field in {"type", "parent_id"}:
        item = await uow.work_items.get_by_id(item_id)
        assert item is not None  # ruff: ignore[assert] (held changes name existing items)
        await move_item(
            uow,
            ctx,
            item_id,
            parse_literal(text or "", ITEM_TYPES, "type")
            if field == "type"
            else item.type,
            cast(UUID | None, value) if field == "parent_id" else item.parent_id,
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
    if apply:
        await _apply_value(uow, ctx, change)
    settled = evolve(
        change,
        state="settled",
        settled_by_person_id=person,
        settled_at=ctx.at,
        settled_outcome="applied" if apply else "refused",
    )
    await uow.tracker_changes.save(settled)
    await uow.commit()
    return settled


@define(frozen=True, slots=True)
class UndoResult:
    """``undone`` False means someone changed the field since: both values are shown."""

    undone: bool
    agent_value: str | None
    current_value: str | None
    restored_value: str | None


async def undo_change(
    uow: UnitOfWorkProtocol, ctx: WriteContext, change_id: UUID
) -> UndoResult:
    """Undo an agent's applied change to an item's field, unless the field changed since."""
    recorder = ChangeRecorder.start(ctx)
    if ctx.actor.kind != "person":
        raise ForbiddenError("A person undoes an agent's change")
    change = await _change(uow, change_id)
    if change.actor_kind != "agent" or change.state != "applied":
        raise ValidationError("Only an agent's applied change can be undone")
    if change.record_table != ITEMS:
        raise ValidationError("Only a change to an item's field can be undone here")
    item = await require_item_for_update(uow, change.record_id)
    if change.field == "capture":
        return await _unfile(uow, recorder, item, change)
    made_by_agent = change.field == "ref" and change.old_value is None
    field = "status" if made_by_agent else change.field
    current = as_text(field_value(item, field))
    if not made_by_agent and current != change.new_value:
        return UndoResult(False, change.new_value, current, None)
    restore: object = (
        "dropped" if made_by_agent else parse_field(field, change.old_value)
    )
    await apply_item_changes(
        uow, recorder, item, {field: restore}, {}, reverses=change.id
    )
    await recorder.save(uow)
    await uow.tracker_changes.save(evolve(change, state="undone"))
    await uow.commit()
    return UndoResult(True, change.new_value, current, as_text(restore))


async def _unfile(
    uow: UnitOfWorkProtocol,
    recorder: ChangeRecorder,
    item: WorkItem,
    change: TrackerChange,
) -> UndoResult:
    """Open again the capture the change filed onto the item (its ``value_read`` names
    it), when the undoing person is the capture's or owns the item; nothing when it was
    filed elsewhere since."""
    if change.value_read is None:
        raise ValidationError("This filing names no capture")
    filed = await require_by_id(
        uow.captures.get_by_id, UUID(change.value_read), "Capture"
    )
    items = {i.id: i for i in await uow.work_items.list_all()}
    if recorder.ctx.actor.person_id not in {filed.person_id, owner_of(item, items)}:
        raise ForbiddenError(f"{CAPTURE_NOT_YOURS}, filed onto an item you do not own")
    if filed.filed_item_id != item.id:
        return UndoResult(False, change.new_value, None, None)
    await uow.captures.save(evolve(filed, filed_item_id=None))
    recorder.record(ITEMS, item.id, "capture", filed.text, None, reverses=change.id)
    recorder.record(
        CAPTURES, filed.id, "filed_as", format_ref(item.ref), None, reverses=change.id
    )
    await recorder.save(uow)
    await uow.tracker_changes.save(evolve(change, state="undone"))
    await uow.commit()
    return UndoResult(True, change.new_value, change.new_value, None)


async def held_for(uow: UnitOfWorkProtocol, person_id: UUID) -> list[TrackerChange]:
    """Changes held for this person, newest first."""
    return [
        c
        for c in await uow.tracker_changes.list_by_state("held")
        if c.for_person_id in {person_id, None}
    ]


async def agent_changes_for(
    uow: UnitOfWorkProtocol, person_id: UUID
) -> list[TrackerChange]:
    """Agent changes applied to items this person owns, newest first, with an Undo."""
    items = {i.id: i for i in await uow.work_items.list_all()}
    changes = await uow.tracker_changes.list_by_actor("agent")
    return [
        c
        for c in changes
        if c.state == "applied"
        and c.record_table == ITEMS
        and c.record_id in items
        and owner_of(items[c.record_id], items) == person_id
    ]


async def undo_counts(uow: UnitOfWorkProtocol) -> dict[str, int]:
    """Undone agent changes per token name."""
    changes = await uow.tracker_changes.list_by_state("undone")
    return dict(Counter(c.token_name or "?" for c in changes))
