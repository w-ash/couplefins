"""Create, change, move, and merge work items, each through the one write path."""

from collections.abc import Mapping
from types import MappingProxyType
from uuid import UUID

from attrs import evolve

from src.application.use_cases._shared.tracker_writes import (
    ITEMS,
    ChangeRecorder,
    CreateItemCommand,
    WriteContext,
    apply_item_changes,
    check_item_parent,
    check_no_loop,
    field_value,
    insert_item,
    patched,
    require_item,
    require_item_for_update,
)
from src.domain.entities.work import (
    OPEN_STATUSES,
    ItemType,
    Pick,
    WorkItem,
    children,
    format_ref,
)
from src.domain.exceptions import ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


async def create_item(uow: UnitOfWorkProtocol, command: CreateItemCommand) -> WorkItem:
    """Create an item with a new ref; record a change per field set."""
    recorder = ChangeRecorder.start(command.ctx)
    saved = await insert_item(uow, recorder, command)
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
    value they read (``expect``). A person who says yes to a Proposed project or
    decision with no owner owns it.
    """
    recorder = ChangeRecorder.start(ctx)
    item = await require_item_for_update(uow, item_id)
    saved = await apply_item_changes(
        uow, recorder, item, _owned_on_yes(ctx, item, changes), expect
    )
    await recorder.save(uow)
    await uow.commit()
    return saved


def _owned_on_yes(
    ctx: WriteContext, item: WorkItem, changes: Mapping[str, object]
) -> Mapping[str, object]:
    """The changes, with the person as owner when they open an unowned Proposed project
    or decision."""
    opens = item.status == "proposed" and changes.get("status") in OPEN_STATUSES
    if (
        opens
        and ctx.actor.person_id is not None
        and item.type in {"project", "decision"}
        and changes.get("owner_person_id", item.owner_person_id) is None
    ):
        return {**changes, "owner_person_id": ctx.actor.person_id}
    return changes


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
    await check_item_parent(uow, item_type, parent_id)
    kids = children(item.id, await uow.work_items.list_all())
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
    await check_no_loop(uow, changed=[moved])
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
    kids = children(absorbed.id, await uow.work_items.list_all())
    if any(not k.is_closed for k in kids):
        raise ValidationError("Move or close the items under it before merging")
    formers = (await uow.former_ids.list_all()).get(absorbed.id, [])
    ref = format_ref(absorbed.ref)
    if await uow.former_ids.item_for(ref) is None:
        await uow.former_ids.add_batch([(ref, survivor.id)])
    for former in formers:
        await uow.former_ids.move(former, survivor.id)
    moved_ids = [ref, *formers]
    merged = evolve(absorbed, status="merged", merged_into_id=survivor.id)
    await check_no_loop(uow, changed=[merged])
    await uow.work_items.save(merged)
    recorder.record(ITEMS, absorbed.id, "status", absorbed.status, "merged")
    recorder.record(ITEMS, absorbed.id, "merged_into_id", None, survivor.id)
    recorder.record(ITEMS, survivor.id, "former_ids", None, tuple(moved_ids))
    await recorder.save(uow)
    await uow.commit()
    return merged
