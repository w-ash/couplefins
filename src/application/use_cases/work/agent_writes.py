"""Agent writes, by tier: each change applies at once, is held for the person the token
acts for, or is refused (the "who may change what" table in docs/backlog/v1.17.x.md).

- At once: what a source states plainly: status (done needs a source showing the work
  done, rule 12), dates with a why, waits, the doer, blockers, places, parties, a firm due
  from the party that set it, lead time, and new tasks.
- Held: owner; type and parent; merge; drop; a decision's outcome and settings; area;
  title, target, and sharing; and any stale write (the agent read a value that has since
  changed). New projects, decisions, and options, and a new task whose source is
  unclear, land Proposed, outside counts until an owner says yes.
- Never: choosing an option, a person's notes, and deletes.

Every agent write carries why, source, and the values the agent read (``expect``), and
``dry_run`` (default true) reports what would apply, be held, or be refused without
writing anything.
"""

from collections.abc import Mapping
from datetime import date
from types import MappingProxyType
from typing import Final, Literal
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

type Tier = Literal["apply", "hold", "refuse"]

AT_ONCE: Final = frozenset({
    "status",
    "doer_party_id",
    "waiting_on_party_id",
    "asked_on",
    "expect_by",
    "firm_due",
    "firm_due_set_by_party_id",
    "miss_cost",
    "lead_time_days",
})
NEVER: Final = frozenset({"notes"})
# Statuses an agent sets at once; dropping is held, and a decision's choice is never
# an agent's to make.
_AGENT_STATUSES: Final[frozenset[ItemStatus]] = frozenset({"open", "on_hold", "done"})


def tier_of(field: str, value: object) -> Tier:
    if field in NEVER:
        return "refuse"
    if field == "status":
        if value in {"decided", "final", "merged"}:
            return "refuse"
        return "apply" if value in _AGENT_STATUSES else "hold"
    if field in AT_ONCE:
        return "apply"
    return "hold"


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
        tier = tier_of(name, value)
        read = expect.get(name, current)
        if tier == "refuse":
            reason = "a person's notes" if name in NEVER else "not an agent's to set"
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
    """A new task lands open unless ``proposed``; a new project, decision, or option
    lands Proposed."""
    return "open" if item_type == "task" and not proposed else "proposed"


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
