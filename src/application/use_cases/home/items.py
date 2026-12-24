"""Create, change, order, move, and merge items, each through the one write path."""

from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import Final
from uuid import UUID

from attrs import asdict, evolve

from src.application.use_cases._shared.entity_lookup import require_by_id
from src.application.use_cases._shared.home_writes import (
    CAPTURE,
    CAPTURE_NOT_YOURS,
    ITEM,
    ITEM_ORDER_FIELDS,
    ITEM_PARTY_FIELDS,
    Actor,
    ChangeRecorder,
    CreateItemCommand,
    WriteContext,
    apply_item_changes,
    check_item_parent,
    check_no_loop,
    insert_item,
    lock_order,
    patched,
    place,
    record_fields,
    require_item,
    require_item_for_update,
    require_references,
)
from src.application.use_cases._shared.household_clock import household_date
from src.domain.entities.home import (
    CLOSED_STATUSES,
    ITEM_STATUSES,
    OPEN_STATUSES,
    Capture,
    Change,
    Item,
    ItemType,
    Pick,
    children,
    format_ref,
    owner_of,
)
from src.domain.entities.person import Person
from src.domain.exceptions import ForbiddenError, ValidationError
from src.domain.home_order import OrderGroup, ProjectGroup, group_of, members
from src.domain.literals import parse_literal
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


async def create_item(
    uow: UnitOfWorkProtocol, command: CreateItemCommand
) -> tuple[Item, Change | None]:
    """Create an item with a new ref; record a change per field set. Return the item
    and the write's first change, as ``update_item`` does."""
    recorder = ChangeRecorder.start(command.ctx)
    saved = await insert_item(uow, recorder, command)
    first = await recorder.save(uow)
    await uow.commit()
    return saved, first


async def update_item(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    item_id: UUID,
    changes: Mapping[str, object],
    expect: Mapping[str, str | None] = MappingProxyType({}),
) -> tuple[Item, Change | None]:
    """Change an item's fields. Raise ValidationError when a rule refuses it. Return
    the item and the write's first change, which an undo of it names; None when
    nothing changed.

    The item's row is locked for the write. A person's write applies even when the
    value they read has since changed; the change keeps the value it replaced and the
    value they read (``expect``). An agent's write applies the same way. Whoever opens
    a Proposed project or decision with no owner owns it: a person, or the person an
    agent acts for. A No to a Proposed item an agent filed from a capture puts the
    capture back on its person's Captured list.
    """
    recorder = ChangeRecorder.start(ctx)
    # Before the item's row, the order in which a party merge takes them.
    if changes.keys() & set(ITEM_ORDER_FIELDS):
        await lock_order(uow)
    elif changes.keys() & set(ITEM_PARTY_FIELDS):
        await uow.parties.lock_names()
    item = await require_item_for_update(uow, item_id)
    saved = await apply_item_changes(
        uow, recorder, item, _owned_on_yes(ctx, item, changes), expect
    )
    if _is_no(item, changes):
        await _no_reopens_capture(uow, recorder, item)
    first = await recorder.save(uow)
    await uow.commit()
    return saved, first


async def reorder_item(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    item_id: UUID,
    group: OrderGroup,
    before_id: UUID | None = None,
    after_id: UUID | None = None,
) -> Change | None:
    """Put an item in a group, next to one of its items: before ``before_id``, or after
    ``after_id``; with neither, last. Return the write's first change, as
    ``update_item`` does; None for a drop in place.

    Raise ValidationError for a neighbor that is not in the group, and for a group of
    another kind than the item's.
    """
    recorder = ChangeRecorder.start(ctx)
    await lock_order(uow)
    item = await require_item_for_update(uow, item_id)
    if type(group) is not type(group_of(item)):
        raise ValidationError("A project moves among projects, and a step among steps")
    index = None
    if (neighbor_id := before_id or after_id) is not None:
        neighbor = await require_item(uow, neighbor_id)
        if neighbor.id == item.id:
            raise ValidationError("An item goes before or after another one")
        if group_of(neighbor) != group:
            raise ValidationError(
                f"{neighbor.title} is not in that group; reload the list"
            )
        order = members(group, await uow.items.list_all())
        others = [i for i in order if i != item.id]
        index = others.index(neighbor.id) + (before_id is None)
    if isinstance(group, ProjectGroup):
        changes = {**asdict(group), "position": index}
        await apply_item_changes(uow, recorder, item, changes, {})
    else:
        await apply_move(
            uow,
            recorder,
            item,
            item.type,
            group.parent_id,
            also={"position": index},
        )
    first = await recorder.save(uow)
    await uow.commit()
    return first


def reviews(person_id: UUID | None, item: Item, items: Mapping[UUID, Item]) -> bool:
    """Whether the person reviews agent changes on the item: its owner does, and either
    person does on an item no one owns."""
    return owner_of(item, items) in {person_id, None}


def check_capture_actor(actor: Actor, capture: Capture) -> None:
    """Refuse a writer who may not act on the capture. Either person files, dismisses,
    reopens, or undoes any capture; an agent acts only on the captures of the person it
    acts for."""
    if actor.kind == "person" or (
        actor.kind == "agent" and actor.for_person_id == capture.person_id
    ):
        return
    raise ForbiddenError(
        f"{CAPTURE_NOT_YOURS}: an agent acts only on the captures of the person it "
        "acts for"
    )


def capture_context(
    ctx: WriteContext, capture: Capture, capturer: Person | None
) -> WriteContext:
    """The context of a write on the capture, once ``check_capture_actor`` allows it.
    The capture is the source; the source names ``capturer``, the capture's person,
    when the writer neither is nor acts for them."""
    check_capture_actor(ctx.actor, capture)
    own = capture.person_id in {ctx.actor.person_id, ctx.actor.for_person_id}
    by = f" by {capturer.name}" if capturer and not own else ""
    day = household_date(capture.captured_at).isoformat()
    return evolve(ctx, source=f"Captured{by} on the daily notice, {day}")


def reopen_capture(
    recorder: ChangeRecorder,
    item: Item,
    filing: Change,
    capture: Capture,
) -> Capture:
    """The capture filed onto the item, open again and no longer filed, with both
    changes recorded as the reversal of the filing, when the writer may act on the
    capture. The caller saves it."""
    check_capture_actor(recorder.ctx.actor, capture)
    return _reopened(recorder, item, filing, capture)


def _reopened(
    recorder: ChangeRecorder,
    item: Item,
    filing: Change,
    capture: Capture,
) -> Capture:
    recorder.record(ITEM, item.id, "capture", capture.text, None, reverses=filing.id)
    recorder.record(
        CAPTURE,
        capture.id,
        "filed_as",
        format_ref(item.ref),
        None,
        reverses=filing.id,
    )
    return evolve(capture, filed_item_id=None)


def _is_no(item: Item, changes: Mapping[str, object]) -> bool:
    return item.status == "proposed" and changes.get("status") == "dropped"


async def _no_reopens_capture(
    uow: UnitOfWorkProtocol, recorder: ChangeRecorder, item: Item
) -> None:
    """On a No, reopen the capture an agent filed this item from, if it is still filed
    here."""
    filing = next(
        (
            c
            for c in await uow.changes.list_for_records([item.id])
            if c.field == "capture"
            and c.new_value is not None
            and c.record_kind == ITEM
            and c.actor_kind == "agent"
            and c.state == "applied"
        ),
        None,
    )
    if filing is None or filing.value_read is None:
        return
    capture = await require_by_id(
        uow.captures.get_by_id, UUID(filing.value_read), "Capture"
    )
    if capture.filed_item_id != item.id:
        return
    # A No by anyone, either person's agent included, reopens it: the capture goes
    # back with the item it was filed as.
    await uow.captures.save(_reopened(recorder, item, filing, capture))


def _owned_on_yes(
    ctx: WriteContext, item: Item, changes: Mapping[str, object]
) -> Mapping[str, object]:
    """The changes, with the writer's person as owner when they open an unowned
    Proposed project or decision."""
    opens = item.status == "proposed" and changes.get("status") in OPEN_STATUSES
    person = ctx.actor.person_id or ctx.actor.for_person_id
    if (
        opens
        and person is not None
        and item.type in {"project", "decision"}
        and changes.get("owner_person_id", item.owner_person_id) is None
    ):
        return {**changes, "owner_person_id": person}
    return changes


async def move_item(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    item_id: UUID,
    item_type: ItemType,
    parent_id: UUID | None,
    pick: Pick | None = None,
) -> Item:
    """Promote, demote, or re-parent: a new type and parent. The ref never changes."""
    recorder = ChangeRecorder.start(ctx)
    await lock_order(uow)
    item = await require_item_for_update(uow, item_id)
    saved = await apply_move(uow, recorder, item, item_type, parent_id, pick)
    await recorder.save(uow)
    await uow.commit()
    return saved


# What a move clears when it no longer fits the item's new type or parent.
CLEARED_BY_MOVE: Final = ("pick", "owner_person_id", "phase_id", "priority")
# What a move may change, in the order its changes are recorded.
_MOVED_FIELDS: Final = ("type", "parent_id", *CLEARED_BY_MOVE)


async def apply_move(  # ruff: ignore[too-many-parameters] (a move has these parts)
    uow: UnitOfWorkProtocol,
    recorder: ChangeRecorder,
    item: Item,
    item_type: ItemType,
    parent_id: UUID | None,
    pick: Pick | None = None,
    *,
    also: Mapping[str, object] = MappingProxyType({}),
    reverses: Mapping[str, UUID] = MappingProxyType({}),
) -> Item:
    """Give the item a new type and parent, under every rule, and record each change.

    What no longer fits is cleared: a pick off anything but a decision, an owner off
    anything but a project or decision, and a phase and priority off anything but a
    project. A done item never becomes a decision or option. An item in a new group goes
    last in it, unless ``also`` gives a position. ``also`` sets other fields with the
    move: an undo's restored values, an agent's, or a drop's position. ``reverses``
    names, by field, the change each undoes. The caller holds ``lock_order``, saves the
    changes, and commits.
    """
    moved, changes = await plan_move(uow, item, item_type, parent_id, pick, also=also)
    saved = await place(uow, item, moved, changes)
    record_fields(recorder, item, saved, (*_MOVED_FIELDS, *changes), reverses=reverses)
    return saved


async def plan_move(
    uow: UnitOfWorkProtocol,
    item: Item,
    item_type: ItemType,
    parent_id: UUID | None,
    pick: Pick | None = None,
    *,
    also: Mapping[str, object] = MappingProxyType({}),
) -> tuple[Item, dict[str, object]]:
    """The item as ``apply_move`` would save it, and the changes, under every rule;
    nothing is saved."""
    if item_type in {"decision", "option"} and item.status == "done":
        raise ValidationError("A decision or option is never done; reopen it first")
    await check_item_parent(uow, item_type, parent_id, item.status)
    kids = children(item.id, await uow.items.list_all())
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
    if item_type != "project":
        changes |= {"phase_id": None, "priority": None}
    changes |= also
    moved = patched(item, changes)
    await require_references(uow, moved)
    await check_no_loop(uow, changed=[moved])
    return moved, changes


async def merge_items(
    uow: UnitOfWorkProtocol, ctx: WriteContext, absorbed_id: UUID, survivor_id: UUID
) -> Item:
    """Mark the absorbed item Merged and move its ref and former IDs to the survivor.

    Raise ValidationError while anything under the absorbed item is still open.
    """
    recorder = ChangeRecorder.start(ctx)
    await lock_order(uow)
    absorbed = await require_item_for_update(uow, absorbed_id)
    survivor = await require_item(uow, survivor_id)
    merged = await plan_merge(uow, absorbed, survivor)
    formers = (await uow.item_former_ids.list_all()).get(absorbed.id, [])
    # Its ref first; after an unmerge, its ref's mapping is among its former IDs.
    moved_ids = list(dict.fromkeys([format_ref(absorbed.ref), *formers]))
    for former in moved_ids:
        if await uow.item_former_ids.item_for(former) is None:
            await uow.item_former_ids.add_batch([(former, survivor.id)])
        else:
            await uow.item_former_ids.move(former, survivor.id)
    await uow.items.save(merged)
    recorder.record(ITEM, absorbed.id, "status", absorbed.status, "merged")
    recorder.record(ITEM, absorbed.id, "merged_into_id", None, survivor.id)
    recorder.record(ITEM, survivor.id, "former_ids", None, tuple(moved_ids))
    await recorder.save(uow)
    await uow.commit()
    return merged


async def plan_merge(uow: UnitOfWorkProtocol, absorbed: Item, survivor: Item) -> Item:
    """The absorbed item as a merge would leave it, under every rule; nothing is saved.

    Raise ValidationError while anything under the absorbed item is still open.
    """
    if absorbed.status == "merged":
        raise ValidationError("A merged item stays merged")
    merged = patched(absorbed, {"status": "merged", "merged_into_id": survivor.id})
    if survivor.is_closed:
        raise ValidationError("Merge into an item that is still open")
    kids = children(absorbed.id, await uow.items.list_all())
    if any(not k.is_closed for k in kids):
        raise ValidationError("Move or close the items under it before merging")
    await check_no_loop(uow, changed=[merged])
    return merged


async def unmerge(
    uow: UnitOfWorkProtocol,
    recorder: ChangeRecorder,
    absorbed: Item,
    merge: Sequence[Change],
    formers: Change | None,
) -> Item | None:
    """Undo a merge, for undo only: the absorbed item back at the status it had, merged
    into nothing, with the former IDs the merge moved (``formers``, the survivor's
    change) back on it, each change recorded as the merge's reversal.

    None, and nothing written, when anything moved since: the absorbed item is no
    longer merged into the survivor, or one of those former IDs moved again. Every
    other write keeps a merged item merged.
    """
    status = next((c for c in merge if c.field == "status"), None)
    into = next(c for c in merge if c.field == "merged_into_id")
    survivor_id = UUID(into.new_value or "")
    if (
        status is None
        or absorbed.status != "merged"
        or absorbed.merged_into_id != survivor_id
    ):
        return None
    moved_ids = (formers.new_value or "").split("\n") if formers else []
    found = await uow.item_former_ids.items_for(moved_ids)
    if any(found.get(f) != survivor_id for f in moved_ids):
        return None
    was = parse_literal(status.old_value or "", ITEM_STATUSES, "status")
    restored = patched(absorbed, {"status": was, "merged_into_id": None})
    parent = (
        await uow.items.get_by_id(absorbed.parent_id) if absorbed.parent_id else None
    )
    if parent is not None and parent.status == "merged" and was not in CLOSED_STATUSES:
        return None  # its parent was merged since: it cannot open under it
    for former in moved_ids:
        await uow.item_former_ids.move(former, absorbed.id)
    saved = await uow.items.save(restored)
    recorder.record(ITEM, absorbed.id, "status", "merged", was, reverses=status.id)
    recorder.record(
        ITEM, absorbed.id, "merged_into_id", survivor_id, None, reverses=into.id
    )
    if formers is not None:
        recorder.record(
            ITEM,
            survivor_id,
            "former_ids",
            tuple(moved_ids),
            None,
            reverses=formers.id,
        )
    return saved
