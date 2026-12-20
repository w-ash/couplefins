"""An item's dates. None is ever deleted: a date is cleared to null."""

from datetime import date
from uuid import UUID

from attrs import define, evolve

from src.application.use_cases._shared.home_writes import (
    ITEM_DATE,
    ChangeRecorder,
    WriteContext,
    new_date,
    require_item_for_update,
)
from src.application.use_cases._shared.household_clock import household_date
from src.domain.entities.home import Change, DateKind
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


@define(frozen=True, slots=True)
class SetDateCommand:
    item_id: UUID
    kind: DateKind
    value: date | None
    source: str
    ctx: WriteContext
    confirmed_on: date | None = None
    expect: str | None = None


async def set_date(uow: UnitOfWorkProtocol, command: SetDateCommand) -> Change | None:
    """Set, move, confirm, or clear one of an item's dates, with its source. Return the
    write's first change, which an undo of it names; None when nothing changed."""
    recorder = ChangeRecorder.start(command.ctx)
    await require_item_for_update(uow, command.item_id)
    current = await uow.item_dates.get_for(command.item_id, command.kind)
    confirmed = command.confirmed_on or household_date(command.ctx.at)
    updated = (
        evolve(
            current, value=command.value, source=command.source, confirmed_on=confirmed
        )
        if current is not None
        else new_date(
            command.item_id, command.kind, command.value, command.source, confirmed
        )
    )
    saved = await uow.item_dates.save(updated)
    recorder.record(
        ITEM_DATE,
        command.item_id,
        command.kind,
        current.value if current else None,
        saved.value,
        value_read=command.expect,
    )
    if current is None or current.source != saved.source:
        recorder.record(
            ITEM_DATE,
            command.item_id,
            f"{command.kind}_source",
            current.source if current else None,
            saved.source,
        )
    first = await recorder.save(uow)
    await uow.commit()
    return first
