"""Held changes and undo: the human gate for agent writes.

A held change waits in the change log (state ``held``) until the person its token acts
for settles it: applied, it takes effect as that person's change; refused, nothing
changes. Either way it moves to ``settled``, with who settled it, when, and how. A
deploy or restart loses nothing, since the change log is the store.

An agent's change to an item a person owns can be undone in one step: when the agent's
value is still there, the value it replaced comes back; when someone changed the field
since, undo writes nothing and shows both. An item an agent made undoes to Dropped.
The undo is a change of its own that names the one it reverses, which moves to
``undone``; undos are counted per token.
"""

from collections import Counter
from datetime import date
from typing import Final, cast
from uuid import UUID

from attrs import define, evolve

from src.application.use_cases._shared.tracker_writes import (
    DATES,
    ITEMS,
    ChangeRecorder,
    WriteContext,
    as_text,
    field_value,
    require_item_for_update,
    require_open,
)
from src.application.use_cases.work.items import (
    MergeItemsCommand,
    MergeItemsUseCase,
    MoveItemCommand,
    MoveItemUseCase,
    apply_item_changes,
)
from src.application.use_cases.work.links import SetDateCommand, SetDateUseCase
from src.domain.entities.work import (
    DATE_KINDS,
    ITEM_TYPES,
    DateKind,
    ItemType,
    TrackerChange,
    WorkItem,
)
from src.domain.exceptions import ForbiddenError, NotFoundError, ValidationError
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
    change = await uow.tracker_changes.get_by_id(change_id)
    if change is None:
        raise NotFoundError(f"Change {change_id} not found")
    return change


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
        await SetDateUseCase().execute(
            SetDateCommand(
                item_id=item_id,
                kind=date_kind(field),
                value=date.fromisoformat(text) if text else None,
                source=change.source or "",
                ctx=ctx,
            ),
            uow,
        )
        return
    value = parse_field(field, text)
    if field == "type":
        item = await uow.work_items.get_by_id(item_id)
        assert item is not None  # ruff: ignore[assert] (held changes name existing items)
        await MoveItemUseCase().execute(
            MoveItemCommand(
                item_id=item_id,
                type=item_type(text or ""),
                parent_id=item.parent_id,
                ctx=ctx,
            ),  # pyright: ignore[reportArgumentType]
            uow,
        )
        return
    if field == "parent_id":
        item = await uow.work_items.get_by_id(item_id)
        assert item is not None  # ruff: ignore[assert] (held changes name existing items)
        await MoveItemUseCase().execute(
            MoveItemCommand(
                item_id=item_id,
                type=item.type,
                parent_id=cast(UUID | None, value),
                ctx=ctx,
            ),
            uow,
        )
        return
    if field == "merged_into_id":
        await MergeItemsUseCase().execute(
            MergeItemsCommand(
                absorbed_id=item_id, survivor_id=cast(UUID, value), ctx=ctx
            ),
            uow,
        )
        return
    recorder = ChangeRecorder.start(ctx)
    async with uow:
        item = await require_item_for_update(uow, item_id)
        await apply_item_changes(uow, recorder, item, {field: value}, {})
        await recorder.save(uow)
        await uow.commit()


@define(frozen=True, slots=True)
class SettleCommand:
    change_id: UUID
    apply: bool
    ctx: WriteContext


@define(slots=True)
class SettleChangeUseCase:
    async def execute(
        self, command: SettleCommand, uow: UnitOfWorkProtocol
    ) -> TrackerChange:
        """Apply or refuse a held change, as the person it is held for."""
        require_open(command.ctx)
        async with uow:
            change = await _change(uow, command.change_id)
            if change.state != "held":
                raise ValidationError("Only a held change is settled")
            person = _settler(command.ctx, change)
        if command.apply:
            await _apply_value(uow, command.ctx, change)
        async with uow:
            settled = evolve(
                change,
                state="settled",
                settled_by_person_id=person,
                settled_at=command.ctx.when,
                settled_outcome="applied" if command.apply else "refused",
            )
            await uow.tracker_changes.save(settled)
            await uow.commit()
            return settled


@define(frozen=True, slots=True)
class UndoCommand:
    change_id: UUID
    ctx: WriteContext


@define(frozen=True, slots=True)
class UndoResult:
    """``undone`` False means someone changed the field since: both values are shown."""

    undone: bool
    agent_value: str | None
    current_value: str | None
    restored_value: str | None


@define(slots=True)
class UndoChangeUseCase:
    async def execute(
        self, command: UndoCommand, uow: UnitOfWorkProtocol
    ) -> UndoResult:
        recorder = ChangeRecorder.start(command.ctx)
        if command.ctx.actor.kind != "person":
            raise ForbiddenError("A person undoes an agent's change")
        async with uow:
            change = await _change(uow, command.change_id)
            if change.actor_kind != "agent" or change.state != "applied":
                raise ValidationError("Only an agent's applied change can be undone")
            if change.record_table != ITEMS:
                raise ValidationError(
                    "Only a change to an item's field can be undone here"
                )
            item = await require_item_for_update(uow, change.record_id)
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


async def held_for(uow: UnitOfWorkProtocol, person_id: UUID) -> list[TrackerChange]:
    """Changes held for this person, newest first."""
    async with uow:
        return [
            c
            for c in await uow.tracker_changes.list_by_state("held")
            if c.for_person_id in {person_id, None}
        ]


def _owner_of(item: WorkItem, by_id: dict[UUID, WorkItem]) -> UUID | None:
    node: WorkItem | None = item
    seen: set[UUID] = set()
    while node is not None and node.id not in seen:
        seen.add(node.id)
        if node.owner_person_id is not None:
            return node.owner_person_id
        node = by_id.get(node.parent_id) if node.parent_id else None
    return None


async def agent_changes_for(
    uow: UnitOfWorkProtocol, person_id: UUID
) -> list[TrackerChange]:
    """Agent changes applied to items this person owns, newest first, with an Undo."""
    async with uow:
        items = {i.id: i for i in await uow.work_items.list_all()}
        changes = await uow.tracker_changes.list_by_actor("agent")
    return [
        c
        for c in changes
        if c.state == "applied"
        and c.record_table == ITEMS
        and c.record_id in items
        and _owner_of(items[c.record_id], items) == person_id
    ]


async def undo_counts(uow: UnitOfWorkProtocol) -> dict[str, int]:
    """Undone agent changes per token name."""
    async with uow:
        changes = await uow.tracker_changes.list_by_state("undone")
    return dict(Counter(c.token_name or "?" for c in changes))


def item_type(text: str) -> ItemType:
    for t in ITEM_TYPES:
        if t == text:
            return t
    raise ValidationError(f"Unknown type {text}")


def date_kind(text: str) -> DateKind:
    for k in DATE_KINDS:
        if k == text:
            return k
    raise ValidationError(f"Unknown date kind {text}")
