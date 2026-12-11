"""Create, change, move, and merge work items, each through the one write path."""

from collections.abc import Mapping
from types import MappingProxyType
from uuid import UUID, uuid4

from attrs import define, evolve

from src.application.use_cases._shared.entity_lookup import require_by_id
from src.application.use_cases._shared.tracker_writes import (
    ITEMS,
    UPDATABLE,
    ChangeRecorder,
    WriteContext,
    apply_item_changes,
    built,
    check_fallback,
    check_no_loop,
    field_value,
    patched,
    require_item,
    require_item_for_update,
)
from src.domain.entities.work import ItemStatus, ItemType, Pick, WorkItem, format_ref
from src.domain.exceptions import ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


async def _check_parent(
    uow: UnitOfWorkProtocol, item_type: ItemType, parent_id: UUID | None
) -> None:
    """An option sits under a decision; a project has no parent; any other item has one."""
    if item_type == "project":
        if parent_id is not None:
            raise ValidationError("A project has no parent")
        return
    if parent_id is None:
        raise ValidationError(f"A {item_type} sits under another item")
    parent = await require_by_id(uow.work_items.get_by_id, parent_id, "Parent")
    if item_type == "option" and parent.type != "decision":
        raise ValidationError("An option sits under a decision")
    if parent.status == "merged":
        raise ValidationError("That parent was merged into another item")


@define(frozen=True, slots=True)
class CreateItemCommand:
    type: ItemType
    title: str
    parent_id: UUID | None
    ctx: WriteContext
    status: ItemStatus = "open"
    fields: Mapping[str, object] = {}


async def create_item(uow: UnitOfWorkProtocol, command: CreateItemCommand) -> WorkItem:
    """Create an item with a new ref; record a change per field set."""
    recorder = ChangeRecorder.start(command.ctx)
    unknown = set(command.fields) - UPDATABLE - {"status"}
    if unknown:
        raise ValidationError(f"Cannot set {', '.join(sorted(unknown))} here")
    await _check_parent(uow, command.type, command.parent_id)
    pick: Pick | None = "one" if command.type == "decision" else None
    base = {"pick": pick, **command.fields}
    item = built(
        WorkItem,
        id=uuid4(),
        ref=await uow.work_items.next_ref(),
        type=command.type,
        title=command.title.strip(),
        parent_id=command.parent_id,
        status=command.status,
        created_at=command.ctx.at,
        **base,  # pyright: ignore[reportArgumentType]
    )
    await check_fallback(uow, item)
    saved = await uow.work_items.save(item)
    recorder.record(ITEMS, item.id, "ref", None, format_ref(item.ref))
    recorder.record_entity(ITEMS, None, saved, saved.id)
    await recorder.save(uow)
    await uow.commit()
    return saved


async def update_item(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    item_id: UUID,
    changes: Mapping[str, object],
    expect: Mapping[str, str | None] = MappingProxyType({}),
) -> WorkItem:
    """Change an item's fields. Raise ValidationError when a rule refuses it.

    The item's row is locked for the write. A person's write applies even when the
    value they read has since changed; the change keeps the value it replaced and the
    value they read (``expect``).
    """
    recorder = ChangeRecorder.start(ctx)
    item = await require_item_for_update(uow, item_id)
    saved = await apply_item_changes(uow, recorder, item, changes, expect)
    await recorder.save(uow)
    await uow.commit()
    return saved


async def move_item(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    item_id: UUID,
    item_type: ItemType,
    parent_id: UUID | None,
    pick: Pick | None = None,
) -> WorkItem:
    """Promote, demote, or re-parent: a new type and parent. The ref never changes."""
    recorder = ChangeRecorder.start(ctx)
    item = await require_item(uow, item_id)
    await _check_parent(uow, item_type, parent_id)
    kids = [i for i in await uow.work_items.list_all() if i.parent_id == item.id]
    if item_type != "decision" and any(k.type == "option" for k in kids):
        raise ValidationError("Only a decision holds options")
    pick = pick or (item.pick if item_type == "decision" else None)
    if item_type == "decision" and pick is None:
        pick = "one"
    changes: dict[str, object] = {
        "type": item_type,
        "parent_id": parent_id,
        "pick": pick,
    }
    if item_type not in {"project", "decision"}:
        changes["owner_person_id"] = None
    moved = patched(item, changes)
    await check_no_loop(uow, moved=[moved])
    saved = await uow.work_items.save(moved)
    for name in ("type", "parent_id", "pick", "owner_person_id"):
        recorder.record(
            ITEMS, item.id, name, field_value(item, name), field_value(saved, name)
        )
    await recorder.save(uow)
    await uow.commit()
    return saved


async def merge_items(
    uow: UnitOfWorkProtocol, ctx: WriteContext, absorbed_id: UUID, survivor_id: UUID
) -> WorkItem:
    """Mark the absorbed item Merged and move its ref and former IDs to the survivor.

    Raise ValidationError while anything under the absorbed item is still open.
    """
    recorder = ChangeRecorder.start(ctx)
    if absorbed_id == survivor_id:
        raise ValidationError("An item cannot be merged into itself")
    absorbed = await require_item(uow, absorbed_id)
    survivor = await require_item(uow, survivor_id)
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
