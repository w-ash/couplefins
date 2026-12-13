"""Agent writes, by tier (``src/domain/work_tiers.py``): each change applies at once, is
held for the person the token acts for, or is refused.

Type, parent, and merge are not plain fields and are refused here. A field whose value
changed since the agent read it (``expect``) is held. A new project, decision, or
option, and a new task whose source is unclear, land Proposed until an owner says yes.

Parties, places, and an item's places apply at once: the tier table makes them an agent's
to write when a source states them. An agent names a party or place by its id, name, or
other name, and never adds a second record under a name one already holds.

Every agent write carries why and source. A dry run is the same call rolled back
(``dry_run_use_case``), so it runs every check the write runs.
"""

from collections.abc import Mapping, Sequence
from datetime import date
from types import MappingProxyType
from typing import Final, Literal, cast
from uuid import UUID

from attrs import define, evolve

from src.application.use_cases._shared.tracker_writes import (
    DATES,
    ITEMS,
    ChangeRecorder,
    CreateItemCommand,
    WriteContext,
    apply_item_changes,
    as_text,
    check_updatable,
    field_value,
    patched,
    require_item,
    require_item_for_update,
    require_open,
    require_references,
)
from src.application.use_cases.work.items import (
    CLEARED_BY_MOVE,
    apply_move,
    create_item,
)
from src.application.use_cases.work.links import (
    SetDateCommand,
    add_item_place,
    end_item_place,
    set_date,
)
from src.application.use_cases.work.reads import find_item
from src.application.use_cases.work.records import (
    create_party,
    create_phase,
    create_place,
    update_party,
    update_phase,
    update_place,
)
from src.domain.entities.work import (
    DateKind,
    ItemType,
    Party,
    PartyKind,
    Phase,
    Place,
    WorkItem,
    fold_name,
    format_ref,
    named_record,
    names_of,
    owner_of,
)
from src.domain.exceptions import DomainError, ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.work_tiers import (
    NEVER,
    agent_new_status,
    status_refusal,
    status_tier,
    tier_of,
)


@define(frozen=True, slots=True)
class FieldOutcome:
    field: str
    outcome: Literal["applied", "held", "refused"]
    old: str | None
    new: str | None
    reason: str = ""


@define(frozen=True, slots=True)
class AgentUpdateResult:
    item: WorkItem
    fields: tuple[FieldOutcome, ...]


def _require_agent(ctx: WriteContext) -> None:
    """Refuse a closed tracker first, then a writer that is not an agent for a person."""
    require_open(ctx)
    if ctx.actor.kind != "agent" or ctx.actor.for_person_id is None:
        raise ValidationError(
            "An agent write needs an agent token that acts for a person"
        )


async def agent_update_item(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    item_id: UUID,
    changes: Mapping[str, object],
    expect: Mapping[str, str | None] = MappingProxyType({}),
) -> AgentUpdateResult:
    """Apply, hold, or refuse each field change by tier; a stale field is held.

    Raise ValidationError when every change is refused, naming why.
    """
    _require_agent(ctx)
    recorder = ChangeRecorder.start(ctx)
    check_updatable(changes)
    item = await require_item_for_update(uow, item_id)
    outcomes: list[FieldOutcome] = []
    apply: dict[str, object] = {}
    for name, value in changes.items():
        current = as_text(field_value(item, name))
        new = as_text(value)
        tier = tier_of(item.type, item.status, name, value)
        read = expect.get(name, current)
        if tier == "refuse":
            reason = (
                "a person's notes"
                if name in NEVER
                else status_refusal(item.type, item.status, value)
            )
            outcomes.append(FieldOutcome(name, "refused", current, new, reason))
            continue
        if read != current:
            tier = "hold"
            reason = f"stale: read {read!r}, now {current!r}"
        else:
            reason = "" if tier == "apply" else "held for the owner"
        if tier == "apply":
            apply[name] = value
            outcomes.append(FieldOutcome(name, "applied", current, new))
            continue
        outcomes.append(FieldOutcome(name, "held", current, new, reason))
        recorder.record(
            ITEMS, item.id, name, current, new, value_read=read, state="held"
        )
    if outcomes and all(o.outcome == "refused" for o in outcomes):
        raise ValidationError(
            "Refused: " + "; ".join(f"{o.field} ({o.reason})" for o in outcomes)
        )
    # A change held now must be one its person can settle: the item with every change
    # not refused keeps every rule.
    taken = {o.field: changes[o.field] for o in outcomes if o.outcome != "refused"}
    await require_references(uow, patched(item, taken))
    saved = (
        await apply_item_changes(
            uow, recorder, item, apply, {k: expect.get(k) for k in apply}
        )
        if apply
        else item
    )
    await recorder.save(uow)
    await uow.commit()
    return AgentUpdateResult(item=saved, fields=tuple(outcomes))


@define(frozen=True, slots=True)
class AgentCreateCommand:
    type: ItemType
    title: str
    parent_id: UUID | None
    ctx: WriteContext
    fields: Mapping[str, object] = {}
    # The source does not state the work plainly: the item lands Proposed.
    proposed: bool = False


async def agent_create_item(
    uow: UnitOfWorkProtocol, command: AgentCreateCommand
) -> WorkItem:
    """Create an item open, or Proposed when any part of it is held; a field an agent
    never sets refuses the whole create."""
    _require_agent(command.ctx)
    refused = set(command.fields) & NEVER
    if refused:
        raise ValidationError(
            f"An agent does not set {', '.join(sorted(refused))} on a new item"
        )
    check_updatable(command.fields)
    return await create_item(
        uow,
        CreateItemCommand(
            type=command.type,
            title=command.title,
            parent_id=command.parent_id,
            ctx=command.ctx,
            status=agent_new_status(command.type, command.fields, command.proposed),
            fields=command.fields,
        ),
    )


@define(frozen=True, slots=True)
class AgentDateCommand:
    item_id: UUID
    kind: DateKind
    value: date | None
    ctx: WriteContext
    expect: str | None = None


@define(frozen=True, slots=True)
class AgentDateResult:
    outcome: Literal["applied", "held"]
    old: str | None
    new: str | None


async def agent_set_date(
    uow: UnitOfWorkProtocol, command: AgentDateCommand
) -> AgentDateResult:
    """Dates with a why apply at once; a stale date (the agent read another) is held."""
    ctx = command.ctx
    _require_agent(ctx)
    await require_item_for_update(uow, command.item_id)
    current = await uow.work_dates.get_for(command.item_id, command.kind)
    old = as_text(current.value if current else None)
    new = as_text(command.value)
    if command.expect is not None and command.expect != old:
        recorder = ChangeRecorder.start(ctx)
        recorder.record(
            DATES,
            command.item_id,
            command.kind,
            old,
            new,
            value_read=command.expect,
            state="held",
        )
        await recorder.save(uow)
        await uow.commit()
        return AgentDateResult("held", old, new)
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
    return AgentDateResult("applied", old, new)


@define(frozen=True, slots=True)
class AgentRecordCommand:
    """Add a party or place (``record`` None), or change the one ``record`` names.

    ``changes`` holds ``name``, ``other_names``, a party's ``kind``, and ``part_of``:
    the id, name, or other name of the group or place it is part of, or None.
    """

    ctx: WriteContext
    record: str | None
    changes: Mapping[str, object]


@define(frozen=True, slots=True)
class AgentRecordResult[R: (Party, Place, Phase)]:
    record: R
    part_of: R | None
    added: bool


def _resolved[R: (Party, Place, Phase)](
    records: list[R], command: AgentRecordCommand, what: str, parent_field: str = ""
) -> tuple[R | None, dict[str, object]]:
    """The record to change (None to add) and the changes with ``part_of`` as an id.

    Raise ValidationError for a name another record already holds.
    """
    target = named_record(records, command.record, what) if command.record else None
    changes = dict(command.changes)
    if "part_of" in changes:
        key = changes.pop("part_of")
        changes[parent_field] = (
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


def _parent[R: (Party, Place, Phase)](
    records: list[R], parent_id: UUID | None
) -> R | None:
    return next((r for r in records if r.id == parent_id), None)


async def agent_set_party(
    uow: UnitOfWorkProtocol, command: AgentRecordCommand
) -> AgentRecordResult[Party]:
    """Add a party, or change the one named; applies at once."""
    _require_agent(command.ctx)
    await uow.parties.lock_names()
    parties = await uow.parties.list_all()
    target, changes = _resolved(parties, command, "party", "member_of_id")
    if target is None:
        name, kind = changes.pop("name", None), changes.pop("kind", None)
        if name is None or kind is None:
            raise ValidationError("A new party needs a name and a kind")
        saved = await create_party(
            uow, command.ctx, str(name), cast(PartyKind, kind), changes
        )
    else:
        saved = await update_party(uow, command.ctx, target.id, changes)
    return AgentRecordResult(
        saved, _parent(parties, saved.member_of_id), target is None
    )


async def agent_set_place(
    uow: UnitOfWorkProtocol, command: AgentRecordCommand
) -> AgentRecordResult[Place]:
    """Add a place, or change the one named; applies at once."""
    _require_agent(command.ctx)
    await uow.places.lock_names()
    places = await uow.places.list_all()
    target, changes = _resolved(places, command, "place", "part_of_id")
    if target is None:
        name = changes.pop("name", None)
        if name is None:
            raise ValidationError("A new place needs a name")
        saved = await create_place(uow, command.ctx, str(name), changes)
    else:
        saved = await update_place(uow, command.ctx, target.id, changes)
    return AgentRecordResult(saved, _parent(places, saved.part_of_id), target is None)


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
    """Add a phase, or change the one named (``changes``: name, position, date);
    applies at once."""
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
    return AgentRecordResult(saved, None, target is None)


@define(frozen=True, slots=True)
class AgentMoveCommand:
    """Move an item to another parent (None for a project), or change its type."""

    item: str
    type: ItemType
    parent: str | None


@define(frozen=True, slots=True)
class AgentMoveResult:
    """A moved item, the type and parent ref it had, and each field the move cleared
    with the value it held."""

    item: WorkItem
    was_type: ItemType
    was_parent: str | None
    parent: str | None
    cleared: Mapping[str, str | None]


async def _ref_of(uow: UnitOfWorkProtocol, item_id: UUID | None) -> str | None:
    return format_ref((await require_item(uow, item_id)).ref) if item_id else None


async def agent_move_item(
    uow: UnitOfWorkProtocol, ctx: WriteContext, command: AgentMoveCommand
) -> AgentMoveResult:
    """Move an item, keeping its ref; applies at once. What no longer fits is cleared
    (``apply_move``).

    An agent's move keeps who owns the item: a step made a project or decision keeps
    its owner, and a move that would change the owner is refused. Live work that
    becomes a project, decision, or option lands Proposed, as an agent's new one does,
    and waits for its owner's yes.
    """
    _require_agent(ctx)
    recorder = ChangeRecorder.start(ctx)
    item = await require_item_for_update(uow, (await find_item(uow, command.item)).id)
    parent = await find_item(uow, command.parent) if command.parent else None
    items = {i.id: i for i in await uow.work_items.list_all()}
    owner = owner_of(item, items)
    also: dict[str, object] = {}
    if command.type != item.type:
        if command.type in {"project", "decision"} and item.owner_person_id is None:
            also["owner_person_id"] = owner
        if (
            item.status in {"open", "on_hold"}
            and status_tier("agent", command.type, None, "open") != "apply"
        ):
            also["status"] = "proposed"
    moved = await apply_move(
        uow, recorder, item, command.type, parent.id if parent else None, also=also
    )
    if owner_of(moved, {**items, moved.id: moved}) != owner:
        raise ValidationError(
            "Moving it changes who owns it: its owner moves it on the Work page"
        )
    await recorder.save(uow)
    await uow.commit()
    cleared = {
        name: as_text(field_value(item, name))
        for name in CLEARED_BY_MOVE
        if field_value(item, name) is not None and field_value(moved, name) is None
    }
    return AgentMoveResult(
        moved,
        item.type,
        await _ref_of(uow, item.parent_id),
        await _ref_of(uow, moved.parent_id),
        cleared,
    )


# The fields a batch orders by: a project's phase and priority, a step's position.
ORDER_FIELDS: Final = frozenset({"phase", "priority", "position"})


@define(frozen=True, slots=True)
class AgentOrderCommand:
    """Set an item's phase (named by id or name), priority, or position."""

    item: str
    changes: Mapping[str, object]


async def agent_order_item(
    uow: UnitOfWorkProtocol, ctx: WriteContext, command: AgentOrderCommand
) -> AgentUpdateResult:
    """Set the order fields of an item; applies at once, or refuses the whole write."""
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
    result = await agent_update_item(uow, ctx, item.id, changes)
    held = [f.field for f in result.fields if f.outcome != "applied"]
    if held:
        raise ValidationError(f"Not applied at once: {', '.join(held)}")
    return result


type BatchStep = AgentRecordCommand | AgentMoveCommand | AgentOrderCommand
type BatchResult = AgentRecordResult[Phase] | AgentMoveResult | AgentUpdateResult


class _OneCommit:
    """The unit of work with each step's commit held back, so a batch commits once
    or not at all."""

    def __init__(self, uow: UnitOfWorkProtocol) -> None:
        self._uow = uow

    def __getattr__(self, name: str) -> object:
        return cast(object, getattr(self._uow, name))

    async def commit(self) -> None:
        """Commit nothing: the batch commits at its end."""


async def agent_apply_batch(
    uow: UnitOfWorkProtocol, ctx: WriteContext, steps: Sequence[BatchStep]
) -> list[BatchResult]:
    """Apply phases, moves, and order fields in one transaction, all or nothing.

    Every step is one of the writes a batch may hold, and each applies at once. Raise
    the first step's error, naming the step by its index; nothing is kept.
    """
    _require_agent(ctx)
    if not steps:
        raise ValidationError("A batch holds at least one change")
    held = cast(UnitOfWorkProtocol, _OneCommit(uow))
    results: list[BatchResult] = []
    for i, step in enumerate(steps):
        try:
            results.append(await _apply_step(held, ctx, step))
        except DomainError as e:
            raise type(e)(f"changes.{i}: {e}") from e
    await uow.commit()
    return results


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
