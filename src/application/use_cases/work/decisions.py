"""Choosing, confirming, and reopening a decision (rule 6).

Choosing turns on the chosen options' work and drops the rest in one write. A decision's
``decided_by`` says who settles it: empty, either person alone (the choice lands Final);
``both``, both people (it lands Decided until the other confirms); or one person's id
(Final when they choose, Decided when the other does). Reopening returns the options to
pending; their unstarted work goes back to waiting on the choice, and started work stays
as it is and is flagged.
"""

from uuid import UUID

from attrs import define, evolve

from src.application.use_cases._shared.tracker_writes import (
    ITEMS,
    ChangeRecorder,
    WriteContext,
    require_item,
)
from src.domain.entities.work import ItemStatus, WorkItem
from src.domain.exceptions import ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol

BOTH = "both"


def landing_status(decision: WorkItem, chooser: UUID) -> ItemStatus:
    if decision.decided_by is None:
        return "final"
    if decision.decided_by == BOTH:
        return "decided"
    return "final" if decision.decided_by == str(chooser) else "decided"


async def _under(uow: UnitOfWorkProtocol, root_id: UUID) -> list[WorkItem]:
    items = await uow.work_items.list_all()
    found: list[WorkItem] = []
    frontier = [root_id]
    while frontier:
        kids = [i for i in items if i.parent_id in frontier]
        found.extend(kids)
        frontier = [k.id for k in kids]
    return found


async def _set(
    uow: UnitOfWorkProtocol,
    recorder: ChangeRecorder,
    item: WorkItem,
    status: ItemStatus,
) -> WorkItem:
    if item.status == status:
        return item
    saved = await uow.work_items.save(evolve(item, status=status))
    recorder.record(ITEMS, item.id, "status", item.status, status)
    return saved


def _person(ctx: WriteContext) -> UUID:
    if ctx.actor.kind != "person" or ctx.actor.person_id is None:
        raise ValidationError("Only a person chooses an option")
    return ctx.actor.person_id


@define(frozen=True, slots=True)
class ChooseOptionsCommand:
    decision_id: UUID
    option_ids: tuple[UUID, ...]
    ctx: WriteContext
    outcome: str | None = None


@define(slots=True)
class ChooseOptionsUseCase:
    async def execute(
        self, command: ChooseOptionsCommand, uow: UnitOfWorkProtocol
    ) -> WorkItem:
        recorder = ChangeRecorder.start(command.ctx)
        chooser = _person(command.ctx)
        async with uow:
            decision = await require_item(uow, command.decision_id)
            if decision.type != "decision":
                raise ValidationError("Only a decision has options to choose")
            if decision.status not in {"open", "on_hold", "decided"}:
                raise ValidationError(
                    f"This decision is {decision.status}; reopen it first"
                )
            items = await uow.work_items.list_all()
            options = [
                i for i in items if i.parent_id == decision.id and i.type == "option"
            ]
            option_ids = {o.id for o in options}
            chosen = set(command.option_ids)
            if not chosen <= option_ids:
                raise ValidationError("Choose among this decision's own options")
            if options and not chosen:
                raise ValidationError("Choose at least one option")
            if decision.pick == "one" and len(chosen) > 1:
                raise ValidationError("This decision takes one option")
            if not options and not (command.outcome or "").strip():
                raise ValidationError(
                    "A decision with no options records its outcome in words"
                )
            for option in options:
                if option.id in chosen:
                    await _set(uow, recorder, option, "decided")
                    continue
                await _set(uow, recorder, option, "dropped")
                for work in await _under(uow, option.id):
                    if work.status in {"open", "on_hold", "proposed"}:
                        await _set(uow, recorder, work, "dropped")
            status = landing_status(decision, chooser)
            updated = evolve(
                decision,
                status=status,
                outcome=command.outcome.strip()
                if command.outcome
                else decision.outcome,
            )
            saved = await uow.work_items.save(updated)
            recorder.record(ITEMS, decision.id, "status", decision.status, status)
            recorder.record(
                ITEMS, decision.id, "outcome", decision.outcome, saved.outcome
            )
            await recorder.save(uow)
            await uow.commit()
            return saved


@define(frozen=True, slots=True)
class DecisionActionCommand:
    decision_id: UUID
    ctx: WriteContext


@define(slots=True)
class ConfirmDecisionUseCase:
    async def execute(
        self, command: DecisionActionCommand, uow: UnitOfWorkProtocol
    ) -> WorkItem:
        """The other person agrees: a Decided decision becomes Final."""
        recorder = ChangeRecorder.start(command.ctx)
        confirmer = _person(command.ctx)
        async with uow:
            decision = await require_item(uow, command.decision_id)
            if decision.status != "decided":
                raise ValidationError("Only a decided decision can be confirmed")
            history = await uow.tracker_changes.list_for_records([decision.id])
            chose = next(
                (
                    c
                    for c in history
                    if c.field == "status" and c.new_value == "decided"
                ),
                None,
            )
            if chose is not None and chose.person_id == confirmer:
                raise ValidationError("The other person confirms a decision you chose")
            saved = await _set(uow, recorder, decision, "final")
            await recorder.save(uow)
            await uow.commit()
            return saved


@define(slots=True)
class ReopenDecisionUseCase:
    async def execute(
        self, command: DecisionActionCommand, uow: UnitOfWorkProtocol
    ) -> WorkItem:
        """Return a decision and its options to pending; unstarted work waits again."""
        recorder = ChangeRecorder.start(command.ctx)
        async with uow:
            decision = await require_item(uow, command.decision_id)
            if decision.status not in {"decided", "final"}:
                raise ValidationError(
                    "Only a decided or final decision can be reopened"
                )
            started = {
                d.item_id
                for d in await uow.work_dates.list_all()
                if d.kind == "started" and d.value is not None
            }
            items = await uow.work_items.list_all()
            for option in [
                i for i in items if i.parent_id == decision.id and i.type == "option"
            ]:
                await _set(uow, recorder, option, "open")
                for work in await _under(uow, option.id):
                    if work.status == "dropped" and work.id not in started:
                        await _set(uow, recorder, work, "open")
            saved = await _set(uow, recorder, decision, "open")
            await recorder.save(uow)
            await uow.commit()
            return saved
