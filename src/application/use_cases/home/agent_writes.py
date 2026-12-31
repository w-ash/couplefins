"""Agent writes: each change applies at once, on any item, whoever owns it, or is
refused when it breaks a rule. Nothing waits for a person's yes.

Type, parent, and merge are not plain fields: they move with ``agent_move_item`` and
``agent_merge_item``. A field whose value changed since the agent read it
(``expect``) applies as a person's stale write does: the change keeps the value read
beside the value it replaced. A new project or decision with no owner given is owned
by the person the token acts for.

An agent names a party, place, or phase by its id, name, or other name, and never adds
a second record under a name one already holds.

Every agent write carries why and source, and each applied change undoes in one step
(``undo_change``). A dry run is the same call rolled back (``dry_run_use_case``), so it
runs every check the write runs.
"""

from collections.abc import Iterable, Mapping, Sequence
from datetime import date
import re
from types import MappingProxyType
from typing import Final, cast
from uuid import UUID

from attrs import define, evolve

from src.application.use_cases._shared.home_writes import (
    ITEM,
    ChangeRecorder,
    CreateItemCommand,
    WriteContext,
    as_text,
    field_value,
    lock_order,
    require_item,
    require_item_for_update,
)
from src.application.use_cases._shared.one_commit import one_commit
from src.application.use_cases.home.decisions import choose_options, reopen_decision
from src.application.use_cases.home.item_dates import SetDateCommand, set_date
from src.application.use_cases.home.item_places import add_item_place, end_item_place
from src.application.use_cases.home.items import (
    CLEARED_BY_MOVE,
    apply_move,
    create_item,
    merge_items,
    update_item,
)
from src.application.use_cases.home.reads import find_item
from src.application.use_cases.home.records import (
    PartyMerge,
    create_party,
    create_phase,
    create_place,
    merge_parties,
    update_party,
    update_phase,
    update_place,
)
from src.application.use_cases.home.undo import undo_batch
from src.application.use_cases.home.undo_records import call_changes
from src.domain.entities.home import (
    Change,
    DateKind,
    Item,
    ItemStatus,
    ItemType,
    Party,
    PartyKind,
    Phase,
    Place,
    descendants,
    fold_name,
    format_ref,
    named_record,
    names_of,
    owner_of,
)
from src.domain.exceptions import DomainError, ValidationError
from src.domain.home_order import group_of, members, numbered
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol

# The types that need an owner of their own while open (rule 2).
_OWNED: Final = frozenset({"project", "decision"})


@define(frozen=True, slots=True)
class FieldChange:
    """One field a write set: the value it replaced and the value it set."""

    field: str
    old: str | None
    new: str | None


@define(frozen=True, slots=True)
class AgentUpdateResult:
    item: Item
    fields: tuple[FieldChange, ...]


def _require_agent(ctx: WriteContext) -> None:
    """Refuse a writer that is not an agent for a person."""
    if ctx.actor.kind != "agent" or ctx.actor.for_person_id is None:
        raise ValidationError(
            "An agent write needs an agent token that acts for a person"
        )


async def agent_update_item(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    item_id: UUID,
    changes: Mapping[str, object],
    expect: Mapping[str, str | None] = frozendict(),
) -> AgentUpdateResult:
    """Apply every field change at once, under every rule (``update_item``); a rule
    broken refuses the whole write. ``expect`` is kept as the value read. The fields
    answered are the ones the call named, and the owner and the place the write set
    beside them."""
    _require_agent(ctx)
    before = await require_item(uow, item_id)
    saved, _ = await update_item(uow, ctx, item_id, changes, expect)
    owner = (
        ["owner_person_id"] if before.owner_person_id != saved.owner_person_id else []
    )
    position = ["position"] if group_of(before) != group_of(saved) else []
    names = dict.fromkeys([*changes, *owner, *position])
    return AgentUpdateResult(item=saved, fields=_field_changes(before, saved, names))


def _field_changes(
    before: object, after: object, names: Iterable[str]
) -> tuple[FieldChange, ...]:
    """Each named field of a record, with its value before and after a write."""
    return tuple(
        FieldChange(n, as_text(field_value(before, n)), as_text(field_value(after, n)))
        for n in names
    )


@define(frozen=True, slots=True)
class AgentCreateCommand:
    type: ItemType
    title: str
    parent_id: UUID | None
    ctx: WriteContext
    fields: Mapping[str, object] = {}


def agent_item_fields(
    ctx: WriteContext, item_type: ItemType, fields: Mapping[str, object]
) -> Mapping[str, object]:
    """A new item's fields, with the token's person as owner of a project or decision
    given none."""
    if item_type in _OWNED and fields.get("owner_person_id") is None:
        return {**fields, "owner_person_id": ctx.actor.for_person_id}
    return fields


async def agent_create_item(
    uow: UnitOfWorkProtocol, command: AgentCreateCommand
) -> Item:
    """Create an item open, at once."""
    _require_agent(command.ctx)
    item, _ = await create_item(
        uow,
        CreateItemCommand(
            type=command.type,
            title=command.title,
            parent_id=command.parent_id,
            ctx=command.ctx,
            fields=agent_item_fields(command.ctx, command.type, command.fields),
        ),
    )
    return item


@define(frozen=True, slots=True)
class AgentDateCommand:
    item_id: UUID
    kind: DateKind
    value: date | None
    ctx: WriteContext
    expect: str | None = None


@define(frozen=True, slots=True)
class AgentDateResult:
    old: str | None
    new: str | None


async def agent_set_date(
    uow: UnitOfWorkProtocol, command: AgentDateCommand
) -> AgentDateResult:
    """Set a date at once; ``expect`` is kept as the value read."""
    ctx = command.ctx
    _require_agent(ctx)
    current = await uow.item_dates.get_for(command.item_id, command.kind)
    await set_date(
        uow,
        SetDateCommand(
            item_id=command.item_id,
            kind=command.kind,
            value=command.value,
            source=ctx.source or "",
            expect=command.expect,
            ctx=ctx,
        ),
    )
    return AgentDateResult(
        as_text(current.value if current else None), as_text(command.value)
    )


@define(frozen=True, slots=True)
class AgentRecordCommand:
    """Add a party, place, or phase (``record`` None), or change the one ``record``
    names.

    ``changes`` holds the record's fields. A field that names another record of the
    same kind (a party's ``member_of``, ``reach_by``, and ``referred_by``; a place's
    ``part_of``) holds its id, name, or other name, or None.
    """

    ctx: WriteContext
    record: str | None
    changes: Mapping[str, object]


@define(frozen=True, slots=True)
class AgentRecordResult[R: (Party, Place, Phase)]:
    """The record as saved, each record it names by link field, and whether the call
    added it."""

    record: R
    linked: Mapping[str, R | None]
    added: bool


# The fields that name another record of the same kind, and the field each sets.
PARTY_LINKS: Final = MappingProxyType({
    "member_of": "member_of_id",
    "reach_by": "reach_by_id",
    "referred_by": "referred_by_id",
})
PLACE_LINKS: Final = MappingProxyType({"part_of": "part_of_id"})


def _resolved[R: (Party, Place, Phase)](
    records: list[R],
    command: AgentRecordCommand,
    what: str,
    links: Mapping[str, str] = frozendict(),
) -> tuple[R | None, dict[str, object]]:
    """The record to change (None to add) and the changes, each link as an id.

    Raise ValidationError for a name another record already holds.
    """
    target = named_record(records, command.record, what) if command.record else None
    changes = dict(command.changes)
    for name, id_field in links.items():
        if name in changes:
            key = changes.pop(name)
            changes[id_field] = (
                named_record(records, str(key), what).id if key else None
            )
    given = [
        *([changes["name"]] if "name" in changes else []),
        *cast(tuple[str, ...], changes.get("other_names", ())),
    ]
    for name in given:
        holder = next(
            (
                r
                for r in records
                if (target is None or r.id != target.id)
                and fold_name(str(name)) in names_of(r)
            ),
            None,
        )
        if holder is not None:
            raise ValidationError(
                f"A {what} named {name} exists ({holder.id}): change that one"
            )
    return target, changes


def _linked[R: (Party, Place, Phase)](
    records: list[R], saved: R, links: Mapping[str, str]
) -> dict[str, R | None]:
    """Each record the saved one names, by link field."""
    by_id = {r.id: r for r in records}
    return {
        name: by_id.get(cast(UUID, getattr(saved, id_field)))
        for name, id_field in links.items()
    }


async def agent_set_party(
    uow: UnitOfWorkProtocol, command: AgentRecordCommand
) -> AgentRecordResult[Party]:
    """Add a party, or change the one named; applies at once."""
    _require_agent(command.ctx)
    await uow.parties.lock_names()
    parties = await uow.parties.list_all()
    target, changes = _resolved(parties, command, "party", PARTY_LINKS)
    if target is None:
        name, kind = changes.pop("name", None), changes.pop("kind", None)
        if name is None or kind is None:
            raise ValidationError("A new party needs a name and a kind")
        saved = await create_party(
            uow, command.ctx, str(name), cast(PartyKind, kind), changes
        )
    else:
        saved, _ = await update_party(uow, command.ctx, target.id, changes)
    return AgentRecordResult(
        saved, _linked(parties, saved, PARTY_LINKS), target is None
    )


@define(frozen=True, slots=True)
class AgentMergePartyCommand:
    """Merge ``party`` into ``into``, each an id, name, or other name: ``into`` stays,
    ``party`` is retired."""

    party: str
    into: str


@define(frozen=True, slots=True)
class FieldDiffered:
    """A field both parties held: the value kept, and the duplicate's, not carried."""

    field: str
    kept: str
    dropped: str


@define(frozen=True, slots=True)
class AgentMergePartyResult:
    """The kept party as saved, the merge, and the fields where the two differed."""

    kept: AgentRecordResult[Party]
    merge: PartyMerge
    differed: tuple[FieldDiffered, ...]


async def agent_merge_party(
    uow: UnitOfWorkProtocol, ctx: WriteContext, command: AgentMergePartyCommand
) -> AgentMergePartyResult:
    """Merge one party into another at once (``merge_parties``). Its undo is
    ``undo_merge``."""
    _require_agent(ctx)
    await uow.parties.lock_names()
    parties = await uow.parties.list_all()
    duplicate = named_record(parties, command.party, "party")
    kept = named_record(parties, command.into, "party")
    merge = await merge_parties(uow, ctx, duplicate.id, kept.id)
    names = {p.id: p.name for p in parties}
    links = {id_field: name for name, id_field in PARTY_LINKS.items()}

    def said(value: object) -> str:
        return names.get(value, str(value)) if isinstance(value, UUID) else str(value)

    return AgentMergePartyResult(
        AgentRecordResult(merge.kept, _linked(parties, merge.kept, PARTY_LINKS), False),
        merge,
        tuple(
            FieldDiffered(links.get(field, field), said(own), said(other))
            for field, (own, other) in merge.differed.items()
        ),
    )


async def agent_set_place(
    uow: UnitOfWorkProtocol, command: AgentRecordCommand
) -> AgentRecordResult[Place]:
    """Add a place, or change the one named; applies at once."""
    _require_agent(command.ctx)
    await uow.places.lock_names()
    places = await uow.places.list_all()
    target, changes = _resolved(places, command, "place", PLACE_LINKS)
    if target is None:
        name = changes.pop("name", None)
        if name is None:
            raise ValidationError("A new place needs a name")
        saved = await create_place(uow, command.ctx, str(name), changes)
    else:
        saved, _ = await update_place(uow, command.ctx, target.id, changes)
    return AgentRecordResult(saved, _linked(places, saved, PLACE_LINKS), target is None)


async def agent_place_item(
    uow: UnitOfWorkProtocol, ctx: WriteContext, item_id: UUID, place: str, *, end: bool
) -> Place:
    """Put an item at the place named, or end it there; applies at once."""
    _require_agent(ctx)
    found = named_record(await uow.places.list_all(), place, "place")
    write = end_item_place if end else add_item_place
    await write(uow, ctx, item_id, found.id)
    return found


async def agent_set_phase(
    uow: UnitOfWorkProtocol, command: AgentRecordCommand
) -> AgentRecordResult[Phase]:
    """Add a phase, or change the one named (``changes``: name, position, starts_on,
    ends_on); applies at once."""
    _require_agent(command.ctx)
    await uow.phases.lock_names()
    phases = await uow.phases.list_all()
    target, changes = _resolved(phases, command, "phase")
    if target is None:
        name, position = changes.pop("name", None), changes.pop("position", None)
        if name is None or position is None:
            raise ValidationError("A new phase needs a name and a position")
        saved = await create_phase(
            uow, command.ctx, str(name), cast(int, position), changes
        )
    else:
        saved = await update_phase(uow, command.ctx, target.id, changes)
    return AgentRecordResult(saved, {}, target is None)


@define(frozen=True, slots=True)
class AgentMoveCommand:
    """Move an item to another parent (None for a project), or change its type."""

    item: str
    type: ItemType
    parent: str | None


@define(frozen=True, slots=True)
class AgentMoveResult:
    """A moved item (as it is now), the type and parent ref it had, and each field the
    move cleared with the value it held."""

    item: Item
    was_type: ItemType
    was_parent: str | None
    parent: str | None
    cleared: Mapping[str, str | None]


async def _ref_of(uow: UnitOfWorkProtocol, item_id: UUID | None) -> str | None:
    return format_ref((await require_item(uow, item_id)).ref) if item_id else None


async def agent_move_item(
    uow: UnitOfWorkProtocol, ctx: WriteContext, command: AgentMoveCommand
) -> AgentMoveResult:
    """Move an item at once, keeping its ref and status. What no longer fits is
    cleared (``apply_move``). A step made a project or decision keeps its owner, else
    the token's person owns it."""
    _require_agent(ctx)
    await lock_order(uow)
    item = await find_item(uow, command.item)
    parent = await find_item(uow, command.parent) if command.parent else None
    items = {i.id: i for i in await uow.items.list_all()}
    owner = owner_of(item, items) or ctx.actor.for_person_id
    also = (
        {"owner_person_id": owner}
        if command.type in _OWNED and item.owner_person_id is None
        else {}
    )
    was_parent = await _ref_of(uow, item.parent_id)
    recorder = ChangeRecorder.start(ctx)
    locked = await require_item_for_update(uow, item.id)
    moved = await apply_move(
        uow, recorder, locked, command.type, parent.id if parent else None, also=also
    )
    await recorder.save(uow)
    await uow.commit()
    cleared = {
        name: as_text(field_value(item, name))
        for name in CLEARED_BY_MOVE
        if field_value(item, name) is not None and field_value(moved, name) is None
    }
    return AgentMoveResult(
        moved, item.type, was_parent, await _ref_of(uow, moved.parent_id), cleared
    )


@define(frozen=True, slots=True)
class AgentMergeCommand:
    """Merge ``item`` into ``into``: ``into`` stays, ``item`` closes Merged."""

    item: str
    into: str


@define(frozen=True, slots=True)
class AgentMergeResult:
    item: Item
    into: str


async def agent_merge_item(
    uow: UnitOfWorkProtocol, ctx: WriteContext, command: AgentMergeCommand
) -> AgentMergeResult:
    """Merge one item into another at once (``merge_items``). Its undo is
    ``unmerge``."""
    _require_agent(ctx)
    absorbed = await find_item(uow, command.item)
    survivor = await find_item(uow, command.into)
    merged = await merge_items(uow, ctx, absorbed.id, survivor.id)
    return AgentMergeResult(merged, format_ref(survivor.ref))


@define(frozen=True, slots=True)
class AgentDeleteResult:
    item: Item
    under: tuple[Item, ...]


async def agent_delete_item(
    uow: UnitOfWorkProtocol, ctx: WriteContext, key: str
) -> AgentDeleteResult:
    """Delete an item an owner says never should have been there, with everything
    under it and every trace of them (``erase``); its group is numbered again. Refuse
    while an item that stays is merged into one, replaces one, or names one as its
    fallback. Each erased item keeps one change, ``deleted`` with its ref, which
    moves the export's version and says who deleted it and why."""
    _require_agent(ctx)
    await lock_order(uow)
    item = await find_item(uow, key)
    items = await uow.items.list_all()
    under = descendants(item.id, items)
    gone = {item.id, *(i.id for i in under)}
    staying = [i for i in items if i.id not in gone]
    naming = [
        format_ref(i.ref)
        for i in staying
        if gone & {i.merged_into_id, i.replaces_id, i.fallback_option_id}
    ]
    if naming:
        raise ValidationError(
            f"{', '.join(naming)} still names it (merged into, replaces, or "
            "fallback): change that first"
        )
    await uow.items.erase(gone)
    positions = {i.id: i.position for i in staying}
    shifted = numbered(members(group_of(item), staying), positions)
    if shifted:
        await uow.items.set_positions(shifted)
    recorder = ChangeRecorder.start(ctx)
    for erased in (item, *under):
        recorder.record(ITEM, erased.id, "deleted", format_ref(erased.ref), None)
    await recorder.save(uow)
    await uow.commit()
    return AgentDeleteResult(item, tuple(under))


@define(frozen=True, slots=True)
class AgentChooseCommand:
    """Choose a decision's options (refs), or record its outcome in words."""

    decision: str
    options: Sequence[str]
    outcome: str | None = None


async def agent_choose(
    uow: UnitOfWorkProtocol, ctx: WriteContext, command: AgentChooseCommand
) -> Item:
    """Record a decision's choice at once, as the person the token acts for
    (``choose_options``): the chosen options are decided, the rest and their unstarted
    work drop, and the decision lands Final whatever its decider rule."""
    _require_agent(ctx)
    # Before the items are read, as ``choose_options`` locks.
    await uow.parties.lock_names()
    decision = await find_item(uow, command.decision)
    options = [(await find_item(uow, o)).id for o in command.options]
    return await choose_options(uow, ctx, decision.id, options, command.outcome)


# Words in quotation marks, straight or curly; an inch mark opens no quote.
_QUOTE: Final = re.compile(r'(?<!\w)"([^"]*)"|“([^“”]*)”')
_WORD: Final = re.compile(r"\w")


def _quotes_a_request(why: str, titles: Iterable[str]) -> bool:
    """Whether the why quotes words that are more than one of the titles."""
    named = {fold_name(t) for t in titles}
    quoted = (a or b for a, b in cast(list[tuple[str, str]], _QUOTE.findall(why)))
    return any(_WORD.search(q) and fold_name(q) not in named for q in quoted)


@define(frozen=True, slots=True)
class AgentReopenResult:
    """The decision, open again, the status it had, and each option and piece of work
    that is open again with it, as it was before."""

    decision: Item
    was: ItemStatus
    reopened: tuple[Item, ...]


async def agent_reopen(
    uow: UnitOfWorkProtocol, ctx: WriteContext, key: str
) -> AgentReopenResult:
    """Reopen a decided or final decision at once (``reopen_decision``), when an owner
    asked for it. The why quotes the owner's words: the app can't check them, but the
    owner reads them on the review page, beside the Undo."""
    _require_agent(ctx)
    # Before the items are read, as ``reopen_decision`` locks.
    await uow.parties.lock_names()
    decision = await find_item(uow, key)
    under = descendants(decision.id, await uow.items.list_all())
    if not _quotes_a_request(ctx.why, [i.title for i in (decision, *under)]):
        raise ValidationError(
            "Reopen a decision only when an owner asks: why quotes the owner's own "
            "words, in quotation marks, not only a title"
        )
    saved = await reopen_decision(uow, ctx, decision.id)
    now = {i.id: i.status for i in await uow.items.list_all()}
    return AgentReopenResult(
        saved, decision.status, tuple(i for i in under if now[i.id] != i.status)
    )


# The fields a batch orders by: a project's phase and priority, an item's position.
ORDER_FIELDS: Final = frozenset({"phase", "priority", "position"})


@define(frozen=True, slots=True)
class AgentOrderCommand:
    """Set an item's phase (named by id or name), priority, or position."""

    item: str
    changes: Mapping[str, object]


async def agent_order_item(
    uow: UnitOfWorkProtocol, ctx: WriteContext, command: AgentOrderCommand
) -> AgentUpdateResult:
    """Set the order fields of an item at once."""
    bad = set(command.changes) - ORDER_FIELDS
    if bad:
        raise ValidationError(f"A batch sets only {', '.join(sorted(ORDER_FIELDS))}")
    item = await find_item(uow, command.item)
    changes = dict(command.changes)
    if "phase" in changes:
        key = changes.pop("phase")
        changes["phase_id"] = (
            named_record(await uow.phases.list_all(), str(key), "phase").id
            if key
            else None
        )
    return await agent_update_item(uow, ctx, item.id, changes)


type BatchStep = (
    AgentRecordCommand | AgentMoveCommand | AgentOrderCommand | AgentMergeCommand
)
type BatchResult = (
    AgentRecordResult[Phase] | AgentMoveResult | AgentUpdateResult | AgentMergeResult
)


@define(frozen=True, slots=True)
class AgentBatchResult:
    """Each step's result, and the batch's id, which ``undo_batch`` takes: its first
    change's, None when it changed nothing."""

    steps: tuple[BatchResult, ...]
    batch: UUID | None


async def agent_apply_batch(
    uow: UnitOfWorkProtocol, ctx: WriteContext, steps: Sequence[BatchStep]
) -> AgentBatchResult:
    """Apply phases, moves, merges, and order fields in one transaction, all kept or
    none. Raise the first step's error, naming the step by its index; nothing is
    kept."""
    _require_agent(ctx)
    if not steps:
        raise ValidationError("A batch holds at least one change")
    # Before any step reads an item: a place is worked out from what was read.
    await lock_order(uow)
    batch = one_commit(uow)
    results: list[BatchResult] = []
    for i, step in enumerate(steps):
        try:
            results.append(await _apply_step(batch, ctx, step))
        except DomainError as e:
            raise type(e)(f"changes.{i}: {e}") from e
    made = await call_changes(uow, ctx.actor.kind, ctx.at, ctx.actor.token_name)
    await uow.commit()
    return AgentBatchResult(tuple(results), made[-1].id if made else None)


async def _apply_step(
    uow: UnitOfWorkProtocol, ctx: WriteContext, step: BatchStep
) -> BatchResult:
    match step:
        case AgentRecordCommand():
            return await agent_set_phase(uow, evolve(step, ctx=ctx))
        case AgentMoveCommand():
            return await agent_move_item(uow, ctx, step)
        case AgentOrderCommand():
            return await agent_order_item(uow, ctx, step)
        case AgentMergeCommand():
            return await agent_merge_item(uow, ctx, step)


@define(frozen=True, slots=True)
class RestoredRecord:
    """An item or phase an undo of a batch set back, each field the batch changed with
    the value the batch left and the value back."""

    record: Item | Phase
    fields: tuple[FieldChange, ...]


@define(frozen=True, slots=True)
class AgentUndoBatchResult:
    """Each item and phase set back, in the order the batch first changed it, and the
    phases the batch added, which stay."""

    restored: tuple[RestoredRecord, ...]
    left: tuple[Phase, ...]


async def agent_undo_batch(
    uow: UnitOfWorkProtocol, ctx: WriteContext, change_id: UUID
) -> AgentUndoBatchResult:
    """Take back the whole batch that made the change, at once (``undo_batch``)."""
    _require_agent(ctx)
    await lock_order(uow)
    items, phases = await _items_and_phases(uow)
    undone = await undo_batch(uow, ctx, change_id, items, phases)
    items_now, phases_now = await _items_and_phases(uow)
    before: dict[UUID, Item | Phase] = {**items, **phases}
    after: dict[UUID, Item | Phase] = {**items_now, **phases_now}

    def restored(write: tuple[Change, ...]) -> RestoredRecord:
        record_id = write[0].record_id
        names = dict.fromkeys(c.field for c in write if c.field != "former_ids")
        return RestoredRecord(
            after[record_id], _field_changes(before[record_id], after[record_id], names)
        )

    await uow.commit()
    return AgentUndoBatchResult(
        tuple(map(restored, undone.parts)), tuple(phases_now[i] for i in undone.left)
    )


async def _items_and_phases(
    uow: UnitOfWorkProtocol,
) -> tuple[dict[UUID, Item], dict[UUID, Phase]]:
    return (
        {i.id: i for i in await uow.items.list_all()},
        {p.id: p for p in await uow.phases.list_all()},
    )
