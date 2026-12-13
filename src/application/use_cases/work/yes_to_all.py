"""Yes to all: a person says yes, in one step, to everything one agent has waiting for
them: the changes held for them and the Proposed items they may answer.

All or nothing: when any one fails, because what it would change has changed since or
a rule now refuses it, nothing is settled and the error names it. Undo stays per item.
"""

from collections.abc import Sequence
from uuid import UUID

from attrs import define

from src.application.use_cases._shared.one_commit import one_commit
from src.application.use_cases._shared.tracker_writes import (
    DATES,
    ITEMS,
    WriteContext,
    as_text,
    field_value,
    require_open,
)
from src.application.use_cases.work.held import held_for, settle_change
from src.application.use_cases.work.items import update_item
from src.domain.entities.work import DATE_KINDS, TrackerChange, WorkItem, owner_of
from src.domain.exceptions import DomainError, ForbiddenError, ValidationError
from src.domain.literals import parse_literal
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


@define(frozen=True, slots=True)
class AgentWaiting:
    """What one agent (by its token's name) has waiting for a person."""

    token_name: str
    proposals: tuple[WorkItem, ...]
    held: tuple[TrackerChange, ...]

    @property
    def count(self) -> int:
        return len(self.proposals) + len(self.held)


async def _proposed_by(
    uow: UnitOfWorkProtocol, items: Sequence[WorkItem]
) -> dict[UUID, str | None]:
    """Each Proposed item's agent: the token whose write made it Proposed, or None
    when a person did."""
    changes = await uow.tracker_changes.list_for_records([i.id for i in items])
    found: dict[UUID, str | None] = {}
    for c in changes:  # newest first: the newest status change made it Proposed
        if c.record_table == ITEMS and c.field == "status" and c.record_id not in found:
            found[c.record_id] = c.token_name if c.actor_kind == "agent" else None
    return found


async def waiting_for(uow: UnitOfWorkProtocol, person_id: UUID) -> list[AgentWaiting]:
    """Per agent, what it has waiting that the person may settle: Proposed items they
    may answer (theirs, or with no owner), oldest first, and changes held for them,
    oldest first."""
    items = {i.id: i for i in await uow.work_items.list_all()}
    proposed = [
        i
        for i in items.values()
        if i.status == "proposed" and owner_of(i, items) in {person_id, None}
    ]
    makers = await _proposed_by(uow, proposed)
    held = [
        c for c in reversed(await held_for(uow, person_id)) if c.actor_kind == "agent"
    ]
    tokens = sorted(
        {t for t in makers.values() if t} | {c.token_name for c in held if c.token_name}
    )
    return [
        AgentWaiting(
            token,
            tuple(
                sorted(
                    (i for i in proposed if makers.get(i.id) == token),
                    key=lambda i: (i.created_at, i.ref),
                )
            ),
            tuple(c for c in held if c.token_name == token),
        )
        for token in tokens
    ]


async def _check_unchanged(uow: UnitOfWorkProtocol, change: TrackerChange) -> None:
    """Raise ValidationError when the value a held change replaces is not the one the
    record holds now, or was not the one the agent read."""
    if change.record_table == ITEMS:
        item = await uow.work_items.get_by_id(change.record_id)
        now = as_text(field_value(item, change.field)) if item else None
    elif change.record_table == DATES:
        found = await uow.work_dates.get_for(
            change.record_id, parse_literal(change.field, DATE_KINDS, "date kind")
        )
        now = as_text(found.value if found else None)
    else:
        return
    read = change.value_read
    if now != change.old_value or (read is not None and read != change.old_value):
        raise ValidationError(f"{change.field} changed since the agent asked")


async def yes_to_all(
    uow: UnitOfWorkProtocol, ctx: WriteContext, token_name: str
) -> int:
    """Say yes to everything the agent has waiting for the person: each Proposed item
    opens, as a Yes does, then each held change applies, oldest first. Return how many.

    All or nothing: raise the first failure, naming its item; nothing is settled.
    """
    require_open(ctx)
    person = ctx.actor.person_id
    if ctx.actor.kind != "person" or person is None:
        raise ForbiddenError("A person says yes")
    waiting = next(
        (w for w in await waiting_for(uow, person) if w.token_name == token_name), None
    )
    if waiting is None or not waiting.count:
        raise ValidationError(f"{token_name} has nothing waiting for you")
    # Every held change is checked against the records as they are before any is
    # settled, so one step's own earlier settles never read as changed since.
    titles = {i.id: i.title for i in await uow.work_items.list_all()}
    for change in waiting.held:
        try:
            await _check_unchanged(uow, change)
        except DomainError as e:
            name = titles.get(change.record_id, change.field)
            raise type(e)(f"{name}: {e}") from e
    held = one_commit(uow)
    for item in waiting.proposals:
        try:
            await update_item(held, ctx, item.id, {"status": "open"})
        except DomainError as e:
            raise type(e)(f"{item.title}: {e}") from e
    settled: set[UUID] = set()
    for change in waiting.held:
        if change.id in settled:
            continue
        try:
            done = await settle_change(held, ctx, change.id, apply=True)
        except DomainError as e:
            name = titles.get(change.record_id, change.field)
            raise type(e)(f"{name}: {e}") from e
        settled |= {c.id for c in await _settled_with(held, done)}
    await uow.commit()
    return waiting.count


async def _settled_with(
    uow: UnitOfWorkProtocol, change: TrackerChange
) -> list[TrackerChange]:
    """The changes settled in the same step as ``change``: a held move's two halves."""
    return [
        c
        for c in await uow.tracker_changes.list_for_records([change.record_id])
        if c.state == "settled"
        and c.settled_at == change.settled_at
        and c.at == change.at
        and c.token_name == change.token_name
    ]
