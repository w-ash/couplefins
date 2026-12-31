"""Choosing, confirming, and reopening a decision (rule 6).

Choosing turns on the chosen options' work and drops the rest in one write. A decision's
``decided_by`` says who settles it: empty, either person alone (the choice lands Final);
``both``, both people (it lands Decided until the other confirms); or one person's id
(Final when they choose, Decided when the other does). ``not_recorded`` marks an
imported decided or final decision whose decider the old record does not name: it
settles nothing and asks no one to decide, and once reopened either person decides. Reopening returns the options to
pending; their unstarted work goes back to waiting on the choice, and started work stays
as it is and is flagged.

An agent chooses for the person its token acts for, who asked for the choice: it lands
Final whatever the decider rule, so no one is asked to confirm it, and the decision's
owner can undo it. An agent reopens a decision when an owner asks, in words its why
quotes (``agent_reopen``); one Undo takes the whole reopening back.
"""

from collections.abc import Sequence
from uuid import UUID

from attrs import evolve

from src.application.use_cases._shared.home_writes import (
    ITEM,
    ChangeRecorder,
    WriteContext,
    require_item,
)
from src.domain.entities.home import (
    BOTH,
    NOT_RECORDED,
    OPEN_STATUSES,
    Item,
    ItemStatus,
    descendants,
)
from src.domain.exceptions import ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


def landing_status(decision: Item, chooser: UUID) -> ItemStatus:
    if decision.decided_by in {None, NOT_RECORDED}:
        return "final"
    if decision.decided_by == BOTH:
        return "decided"
    return "final" if decision.decided_by == str(chooser) else "decided"


async def _set(
    uow: UnitOfWorkProtocol,
    recorder: ChangeRecorder,
    item: Item,
    status: ItemStatus,
) -> Item:
    if item.status == status:
        return item
    saved = await uow.items.save(evolve(item, status=status))
    recorder.record(ITEM, item.id, "status", item.status, status)
    return saved


def _person(ctx: WriteContext) -> UUID:
    """The person who chooses or confirms: the writer, or the person an agent acts for."""
    person = ctx.actor.person_id or ctx.actor.for_person_id
    if person is None:
        raise ValidationError("A person, or an agent for one, chooses an option")
    return person


async def choose_options(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    decision_id: UUID,
    option_ids: Sequence[UUID],
    outcome: str | None = None,
) -> Item:
    """Choose a decision's options: the chosen ones turn on, the rest and their
    unstarted work drop."""
    await uow.parties.lock_names()  # a party merge waits: these save whole items
    recorder = ChangeRecorder.start(ctx)
    chooser = _person(ctx)
    decision = await require_item(uow, decision_id)
    if decision.type != "decision":
        raise ValidationError("Only a decision has options to choose")
    if decision.status not in OPEN_STATUSES:
        raise ValidationError(
            f"This decision is {decision.status}; reopen it first, which an agent does "
            "only when an owner asks for it"
        )
    items = await uow.items.list_all()
    options = [i for i in items if i.parent_id == decision.id and i.type == "option"]
    chosen = set(option_ids)
    if not chosen <= {o.id for o in options}:
        raise ValidationError("Choose among this decision's own options")
    if options and not chosen:
        raise ValidationError("Choose at least one option")
    if decision.pick == "one" and len(chosen) > 1:
        raise ValidationError("This decision takes one option")
    if not options and not (outcome or "").strip():
        raise ValidationError("A decision with no options records its outcome in words")
    for option in options:
        if option.id in chosen:
            await _set(uow, recorder, option, "decided")
            continue
        await _set(uow, recorder, option, "dropped")
        for work in descendants(option.id, items):
            if work.status in {"open", "on_hold", "proposed"}:
                await _set(uow, recorder, work, "dropped")
    status = "final" if ctx.actor.kind == "agent" else landing_status(decision, chooser)
    updated = evolve(
        decision,
        status=status,
        outcome=outcome.strip() if outcome else decision.outcome,
    )
    saved = await uow.items.save(updated)
    recorder.record(ITEM, decision.id, "status", decision.status, status)
    recorder.record(ITEM, decision.id, "outcome", decision.outcome, saved.outcome)
    await recorder.save(uow)
    await uow.commit()
    return saved


async def confirm_decision(
    uow: UnitOfWorkProtocol, ctx: WriteContext, decision_id: UUID
) -> Item:
    """The other person agrees: a Decided decision becomes Final."""
    await uow.parties.lock_names()  # a party merge waits: these save whole items
    recorder = ChangeRecorder.start(ctx)
    confirmer = _person(ctx)
    decision = await require_item(uow, decision_id)
    if decision.status != "decided":
        raise ValidationError("Only a decided decision can be confirmed")
    history = await uow.changes.list_for_records([decision.id])
    chose = next(
        (
            c
            for c in history
            if c.field == "status"
            and c.new_value == "decided"
            # An undo brings a choice back; whoever undid did not choose.
            and c.reverses_change_id is None
        ),
        None,
    )
    if chose is not None and (chose.person_id or chose.for_person_id) == confirmer:
        raise ValidationError("The other person confirms a decision you chose")
    saved = await _set(uow, recorder, decision, "final")
    await recorder.save(uow)
    await uow.commit()
    return saved


async def reopen_decision(
    uow: UnitOfWorkProtocol, ctx: WriteContext, decision_id: UUID
) -> Item:
    """Return a decision and its options to pending; unstarted work waits again. An
    option merged into another item stays merged."""
    await uow.parties.lock_names()  # a party merge waits: these save whole items
    recorder = ChangeRecorder.start(ctx)
    decision = await require_item(uow, decision_id)
    if decision.status not in {"decided", "final"}:
        raise ValidationError("Only a decided or final decision can be reopened")
    started = {
        d.item_id
        for d in await uow.item_dates.list_all()
        if d.kind == "started" and d.value is not None
    }
    items = await uow.items.list_all()
    for option in [
        i
        for i in items
        if i.parent_id == decision.id and i.type == "option" and i.status != "merged"
    ]:
        await _set(uow, recorder, option, "open")
        for work in descendants(option.id, items):
            if work.status == "dropped" and work.id not in started:
                await _set(uow, recorder, work, "open")
    saved = await _set(uow, recorder, decision, "open")
    await recorder.save(uow)
    await uow.commit()
    return saved
