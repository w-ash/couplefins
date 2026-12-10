"""Create, change, move, and merge work items, each through the one write path."""

from collections.abc import Mapping
from typing import Final
from uuid import UUID, uuid4

from attrs import define, evolve

from src.application.use_cases._shared.tracker_writes import (
    ITEMS,
    ChangeRecorder,
    WriteContext,
    check_no_loop,
    field_value,
    patched,
    require_item,
    require_item_for_update,
)
from src.domain.entities.work import (
    ItemStatus,
    ItemType,
    Pick,
    WorkItem,
    format_ref,
)
from src.domain.exceptions import NotFoundError, ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol

# Fields a plain update may change. Type and parent move with MoveItem, merging with
# MergeItems, and a decision's choice with ChooseOptions.
UPDATABLE: Final = frozenset({
    "title",
    "status",
    "owner_person_id",
    "doer_party_id",
    "waiting_on_party_id",
    "asked_on",
    "expect_by",
    "target",
    "firm_due",
    "firm_due_set_by_party_id",
    "miss_cost",
    "lead_time_days",
    "area_key",
    "shared_with",
    "notes",
    "pick",
    "decided_by",
    "outcome",
    "fallback_option_id",
    "replaces_id",
})
# Statuses that keep a parent from being done.
_STILL_OPEN: Final = frozenset({"open", "on_hold"})


async def check_parent(
    uow: UnitOfWorkProtocol, item_type: ItemType, parent_id: UUID | None
) -> None:
    """An option sits under a decision; a project has no parent; any other item has one."""
    if item_type == "project":
        if parent_id is not None:
            raise ValidationError("A project has no parent")
        return
    if parent_id is None:
        raise ValidationError(f"A {item_type} sits under another item")
    parent = await uow.work_items.get_by_id(parent_id)
    if parent is None:
        raise NotFoundError(f"Parent {parent_id} not found")
    if item_type == "option" and parent.type != "decision":
        raise ValidationError("An option sits under a decision")
    if parent.status == "merged":
        raise ValidationError("That parent was merged into another item")


async def check_done(uow: UnitOfWorkProtocol, item: WorkItem) -> None:
    """An item is done only when nothing under it is still open."""
    items = await uow.work_items.list_all()
    frontier, open_under = [item.id], 0
    while frontier:
        kids = [i for i in items if i.parent_id in frontier]
        open_under += sum(1 for k in kids if k.status in _STILL_OPEN)
        frontier = [k.id for k in kids]
    if open_under:
        raise ValidationError(
            f"{open_under} item(s) under this one are still open; finish or drop them first"
        )


async def check_fallback(uow: UnitOfWorkProtocol, item: WorkItem) -> None:
    if item.fallback_option_id is None:
        return
    option = await uow.work_items.get_by_id(item.fallback_option_id)
    if option is None or option.parent_id != item.id or option.type != "option":
        raise ValidationError("A fallback is one of the decision's own options")


@define(frozen=True, slots=True)
class CreateItemCommand:
    type: ItemType
    title: str
    parent_id: UUID | None
    ctx: WriteContext
    status: ItemStatus = "open"
    fields: Mapping[str, object] = {}


@define(slots=True)
class CreateItemUseCase:
    async def execute(
        self, command: CreateItemCommand, uow: UnitOfWorkProtocol
    ) -> WorkItem:
        """Create an item with a new ref; record a change per field set."""
        recorder = ChangeRecorder.start(command.ctx)
        unknown = set(command.fields) - UPDATABLE - {"status"}
        if unknown:
            raise ValidationError(f"Cannot set {', '.join(sorted(unknown))} here")
        async with uow:
            await check_parent(uow, command.type, command.parent_id)
            pick: Pick | None = "one" if command.type == "decision" else None
            base = {"pick": pick, **command.fields}
            try:
                item = WorkItem(
                    id=uuid4(),
                    ref=await uow.work_items.next_ref(),
                    type=command.type,
                    title=command.title.strip(),
                    parent_id=command.parent_id,
                    status=command.status,
                    created_at=command.ctx.when,
                    **base,  # pyright: ignore[reportArgumentType]
                )
            except (TypeError, ValueError) as e:
                raise ValidationError(str(e)) from e
            await check_fallback(uow, item)
            saved = await uow.work_items.save(item)
            recorder.record(ITEMS, item.id, "ref", None, format_ref(item.ref))
            recorder.record_entity(ITEMS, None, saved, saved.id)
            await recorder.save(uow)
            await uow.commit()
            return saved


@define(frozen=True, slots=True)
class UpdateItemCommand:
    item_id: UUID
    changes: Mapping[str, object]
    ctx: WriteContext
    # The value the writer read for each field, recorded beside the change.
    expect: Mapping[str, str | None] = {}


@define(slots=True)
class UpdateItemUseCase:
    async def execute(
        self, command: UpdateItemCommand, uow: UnitOfWorkProtocol
    ) -> WorkItem:
        """Change an item's fields. Raise ValidationError when a rule refuses it.

        The item's row is locked for the write. A person's write applies even when
        the value they read has since changed; the change keeps the value it replaced
        and the value they read.
        """
        recorder = ChangeRecorder.start(command.ctx)
        async with uow:
            item = await require_item_for_update(uow, command.item_id)
            saved = await apply_item_changes(
                uow, recorder, item, command.changes, command.expect
            )
            await recorder.save(uow)
            await uow.commit()
            return saved


async def apply_item_changes(
    uow: UnitOfWorkProtocol,
    recorder: ChangeRecorder,
    item: WorkItem,
    changes: Mapping[str, object],
    expect: Mapping[str, str | None],
    reverses: UUID | None = None,
) -> WorkItem:
    """Apply plain field changes to a locked item, under every rule, and record them.

    ``reverses`` names the change these undo.
    """
    bad = set(changes) - UPDATABLE
    if bad:
        raise ValidationError(f"Cannot change {', '.join(sorted(bad))} here")
    new_status = changes.get("status")
    if new_status in {"decided", "final"}:
        raise ValidationError("Record a decision's choice with Choose")
    if new_status == "merged":
        raise ValidationError("Merge an item with Merge")
    updated = patched(item, changes)
    if updated.status == "done" and item.status != "done":
        await check_done(uow, updated)
    await check_fallback(uow, updated)
    saved = await uow.work_items.save(updated)
    for name in changes:
        recorder.record(
            ITEMS,
            item.id,
            name,
            field_value(item, name),
            field_value(saved, name),
            value_read=expect.get(name),
            reverses=reverses,
        )
    return saved


@define(frozen=True, slots=True)
class MoveItemCommand:
    """Promote, demote, or re-parent: a new type and parent. The ref never changes."""

    item_id: UUID
    type: ItemType
    parent_id: UUID | None
    ctx: WriteContext
    pick: Pick | None = None


@define(slots=True)
class MoveItemUseCase:
    async def execute(
        self, command: MoveItemCommand, uow: UnitOfWorkProtocol
    ) -> WorkItem:
        recorder = ChangeRecorder.start(command.ctx)
        async with uow:
            item = await require_item(uow, command.item_id)
            await check_parent(uow, command.type, command.parent_id)
            kids = [
                i for i in await uow.work_items.list_all() if i.parent_id == item.id
            ]
            if command.type != "decision" and any(k.type == "option" for k in kids):
                raise ValidationError("Only a decision holds options")
            pick = command.pick or (item.pick if command.type == "decision" else None)
            if command.type == "decision" and pick is None:
                pick = "one"
            changes: dict[str, object] = {
                "type": command.type,
                "parent_id": command.parent_id,
                "pick": pick,
            }
            if command.type not in {"project", "decision"}:
                changes["owner_person_id"] = None
            moved = patched(item, changes)
            await check_no_loop(uow, moved=[moved])
            saved = await uow.work_items.save(moved)
            for name in ("type", "parent_id", "pick", "owner_person_id"):
                recorder.record(
                    ITEMS,
                    item.id,
                    name,
                    field_value(item, name),
                    field_value(saved, name),
                )
            await recorder.save(uow)
            await uow.commit()
            return saved


@define(frozen=True, slots=True)
class MergeItemsCommand:
    absorbed_id: UUID
    survivor_id: UUID
    ctx: WriteContext


@define(slots=True)
class MergeItemsUseCase:
    async def execute(
        self, command: MergeItemsCommand, uow: UnitOfWorkProtocol
    ) -> WorkItem:
        """Mark the absorbed item Merged and move its ref and former IDs to the survivor.

        Raise ValidationError while anything under the absorbed item is still open.
        """
        recorder = ChangeRecorder.start(command.ctx)
        if command.absorbed_id == command.survivor_id:
            raise ValidationError("An item cannot be merged into itself")
        async with uow:
            absorbed = await require_item(uow, command.absorbed_id)
            survivor = await require_item(uow, command.survivor_id)
            if survivor.is_closed:
                raise ValidationError("Merge into an item that is still open")
            open_kids = [
                k
                for k in await uow.work_items.list_all()
                if k.parent_id == absorbed.id and not k.is_closed
            ]
            if open_kids:
                raise ValidationError("Move or close the items under it before merging")
            formers = (await uow.former_ids.list_all()).get(absorbed.id, [])
            ref = format_ref(absorbed.ref)
            if await uow.former_ids.item_for(ref) is None:
                await uow.former_ids.add(ref, survivor.id)
            for former in formers:
                await uow.former_ids.move(former, survivor.id)
            moved_ids = [ref, *formers]
            merged = evolve(absorbed, status="merged", merged_into_id=survivor.id)
            await uow.work_items.save(merged)
            recorder.record(ITEMS, absorbed.id, "status", absorbed.status, "merged")
            recorder.record(ITEMS, absorbed.id, "merged_into_id", None, survivor.id)
            recorder.record(ITEMS, survivor.id, "former_ids", None, tuple(moved_ids))
            await recorder.save(uow)
            await uow.commit()
            return merged
