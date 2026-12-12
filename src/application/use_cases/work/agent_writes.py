"""Agent writes, by tier (``src/domain/work_tiers.py``): each change applies at once, is
held for the person the token acts for, or is refused.

Type, parent, and merge are not plain fields and are refused here. A field whose value
changed since the agent read it (``expect``) is held. A new project, decision, or
option, and a new task whose source is unclear, land Proposed until an owner says yes.

Every agent write carries why and source, and ``dry_run`` (default true) reports what
would apply, be held, or be refused without writing anything.
"""

from collections.abc import Mapping
from datetime import date
from types import MappingProxyType
from typing import Literal
from uuid import UUID

from attrs import define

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
    require_item_for_update,
)
from src.application.use_cases.work.items import create_item
from src.application.use_cases.work.links import SetDateCommand, set_date
from src.domain.entities.work import DateKind, ItemStatus, ItemType, WorkItem
from src.domain.exceptions import ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.work_tiers import NEVER, status_refusal, status_tier, tier_of


@define(frozen=True, slots=True)
class FieldOutcome:
    field: str
    outcome: Literal["applied", "held", "refused", "would apply", "would hold"]
    old: str | None
    new: str | None
    reason: str = ""


@define(frozen=True, slots=True)
class AgentUpdateResult:
    item: WorkItem
    fields: tuple[FieldOutcome, ...]


def _require_agent(ctx: WriteContext) -> None:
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
    dry_run: bool = True,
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
            outcomes.append(
                FieldOutcome(
                    name, "would apply" if dry_run else "applied", current, new
                )
            )
            continue
        outcomes.append(
            FieldOutcome(
                name, "would hold" if dry_run else "held", current, new, reason
            )
        )
        if not dry_run:
            recorder.record(
                ITEMS, item.id, name, current, new, value_read=read, state="held"
            )
    if outcomes and all(o.outcome == "refused" for o in outcomes):
        raise ValidationError(
            "Refused: " + "; ".join(f"{o.field} ({o.reason})" for o in outcomes)
        )
    if dry_run:
        return AgentUpdateResult(item=item, fields=tuple(outcomes))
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
    dry_run: bool = True
    # The source does not state the work plainly: the item lands Proposed.
    proposed: bool = False


@define(frozen=True, slots=True)
class AgentCreateResult:
    item: WorkItem | None
    status: ItemStatus


def agent_create_status(item_type: ItemType, proposed: bool = False) -> ItemStatus:
    """The status an agent's new item lands at: open, unless ``proposed`` or the move
    to open is held for its type (``TYPE_MOVES``), when it lands Proposed."""
    if proposed or status_tier("agent", item_type, None, "open") != "apply":
        return "proposed"
    return "open"


async def agent_create_item(
    uow: UnitOfWorkProtocol, command: AgentCreateCommand
) -> AgentCreateResult:
    """Create an item at the status its type lands at; owner and notes are refused."""
    _require_agent(command.ctx)
    refused = set(command.fields) & ({"owner_person_id"} | NEVER)
    if refused:
        raise ValidationError(
            f"An agent does not set {', '.join(sorted(refused))} on a new item"
        )
    check_updatable(command.fields)
    status = agent_create_status(command.type, command.proposed)
    if command.dry_run:
        return AgentCreateResult(item=None, status=status)
    item = await create_item(
        uow,
        CreateItemCommand(
            type=command.type,
            title=command.title,
            parent_id=command.parent_id,
            ctx=command.ctx,
            status=status,
            fields=command.fields,
        ),
    )
    return AgentCreateResult(item=item, status=status)


@define(frozen=True, slots=True)
class AgentDateCommand:
    item_id: UUID
    kind: DateKind
    value: date | None
    ctx: WriteContext
    expect: str | None = None
    dry_run: bool = True


@define(frozen=True, slots=True)
class AgentDateResult:
    outcome: Literal["applied", "held", "would apply", "would hold"]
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
    stale = command.expect is not None and command.expect != old
    if command.dry_run:
        return AgentDateResult("would hold" if stale else "would apply", old, new)
    if stale:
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
