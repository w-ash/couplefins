"""Blockers: one item must finish before another. None is ever deleted: a blocker
ends by the change that ended it."""

from collections.abc import Iterable
from uuid import UUID

from attrs import evolve

from src.application.use_cases._shared.entity_lookup import require_by_id
from src.application.use_cases._shared.home_writes import (
    BLOCKER,
    ChangeRecorder,
    WriteContext,
    check_no_loop,
    new_blocker,
    require_item,
)
from src.domain.entities.home import Blocker, format_ref
from src.domain.exceptions import ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


def active_blocker(
    active: Iterable[Blocker], item_id: UUID, blocker_id: UUID
) -> Blocker | None:
    """The one of the ``active`` blockers by which ``blocker`` blocks ``item``, if any."""
    return next(
        (x for x in active if x.item_id == item_id and x.blocker_id == blocker_id),
        None,
    )


async def add_blocker(
    uow: UnitOfWorkProtocol, ctx: WriteContext, item_id: UUID, blocker_id: UUID
) -> Blocker:
    """``blocker`` blocks ``item``. Refused when it would close a loop (rule 1)."""
    recorder = ChangeRecorder.start(ctx)
    if item_id == blocker_id:
        raise ValidationError("An item cannot block itself")
    item = await require_item(uow, item_id)
    blocker = await require_item(uow, blocker_id)
    # The loop check takes the graph lock, so a blocker a parallel write added is seen.
    _, active = await check_no_loop(uow, added=[(item.id, blocker.id)])
    existing = active_blocker(active, item.id, blocker.id)
    if existing is not None:
        return existing
    added = new_blocker(recorder, item.id, blocker)
    await recorder.save(uow)
    saved = await uow.item_blockers.save(added)
    await uow.commit()
    return saved


async def end_blocker(
    uow: UnitOfWorkProtocol, ctx: WriteContext, record_id: UUID
) -> Blocker:
    """End the blocker record ``record_id``; the change that ended it is kept on it."""
    recorder = ChangeRecorder.start(ctx)
    ended = await require_by_id(uow.item_blockers.get_by_id, record_id, "Blocker")
    if not ended.is_active:
        return ended
    blocking = await require_item(uow, ended.blocker_id)
    change = recorder.record(
        BLOCKER, ended.item_id, "blocked_by", format_ref(blocking.ref), None
    )
    await recorder.save(uow)
    saved = await uow.item_blockers.save(
        evolve(ended, ended_change_id=change.id if change else None)
    )
    await uow.commit()
    return saved


async def end_item_blocker(
    uow: UnitOfWorkProtocol, ctx: WriteContext, item_id: UUID, blocker_id: UUID
) -> bool:
    """End the blocker by which ``blocker`` blocks ``item``. False, and nothing
    written, when it does not block the item itself (one above it can still wait)."""
    active = await uow.item_blockers.list_active()
    found = active_blocker(active, item_id, blocker_id)
    if found is None:
        return False
    await end_blocker(uow, ctx, found.id)
    return True
