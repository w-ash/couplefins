"""Blocked-by links, an item's dates, and an item's places. None is ever deleted:
a link or a place ends by the change that ended it, and a date is cleared to null."""

from datetime import date
from uuid import UUID, uuid4

from attrs import define, evolve

from src.application.use_cases._shared.entity_lookup import require_by_id
from src.application.use_cases._shared.tracker_writes import (
    DATES,
    ITEM_PLACES,
    LINKS,
    ChangeRecorder,
    WriteContext,
    check_no_loop,
    new_date,
    require_item,
)
from src.domain.entities.work import DateKind, ItemDate, ItemPlace, WorkLink, format_ref
from src.domain.exceptions import ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


async def add_link(
    uow: UnitOfWorkProtocol, ctx: WriteContext, item_id: UUID, blocker_id: UUID
) -> WorkLink:
    """``blocker`` blocks ``item``. Refused when it would close a loop (rule 1)."""
    recorder = ChangeRecorder.start(ctx)
    if item_id == blocker_id:
        raise ValidationError("An item cannot block itself")
    item = await require_item(uow, item_id)
    blocker = await require_item(uow, blocker_id)
    await check_no_loop(uow, added=[(item.id, blocker.id)])
    existing = next(
        (
            x
            for x in await uow.work_links.list_active()
            if x.item_id == item.id and x.blocker_id == blocker.id
        ),
        None,
    )
    if existing is not None:
        return existing
    change = recorder.record(
        LINKS, item.id, "blocked_by", None, format_ref(blocker.ref)
    )
    link = WorkLink(
        id=uuid4(),
        item_id=item.id,
        blocker_id=blocker.id,
        added_change_id=change.id if change else None,
        ended_change_id=None,
    )
    await recorder.save(uow)
    saved = await uow.work_links.save(link)
    await uow.commit()
    return saved


async def end_link(
    uow: UnitOfWorkProtocol, ctx: WriteContext, link_id: UUID
) -> WorkLink:
    """End a link; the change that ended it is kept on the link."""
    recorder = ChangeRecorder.start(ctx)
    link = await require_by_id(uow.work_links.get_by_id, link_id, "Link")
    if not link.is_active:
        return link
    blocker = await require_item(uow, link.blocker_id)
    change = recorder.record(
        LINKS, link.item_id, "blocked_by", format_ref(blocker.ref), None
    )
    await recorder.save(uow)
    saved = await uow.work_links.save(
        evolve(link, ended_change_id=change.id if change else None)
    )
    await uow.commit()
    return saved


@define(frozen=True, slots=True)
class SetDateCommand:
    item_id: UUID
    kind: DateKind
    value: date | None
    source: str
    ctx: WriteContext
    confirmed_on: date | None = None
    expect: str | None = None


async def set_date(uow: UnitOfWorkProtocol, command: SetDateCommand) -> ItemDate:
    """Set, move, confirm, or clear one of an item's dates, with its source."""
    recorder = ChangeRecorder.start(command.ctx)
    await require_item(uow, command.item_id)
    current = await uow.work_dates.get_for(command.item_id, command.kind)
    confirmed = command.confirmed_on or command.ctx.at.date()
    updated = (
        evolve(
            current, value=command.value, source=command.source, confirmed_on=confirmed
        )
        if current is not None
        else new_date(
            command.item_id, command.kind, command.value, command.source, confirmed
        )
    )
    saved = await uow.work_dates.save(updated)
    recorder.record(
        DATES,
        command.item_id,
        command.kind,
        current.value if current else None,
        saved.value,
        value_read=command.expect,
    )
    if current is None or current.source != saved.source:
        recorder.record(
            DATES,
            command.item_id,
            f"{command.kind}_source",
            current.source if current else None,
            saved.source,
        )
    await recorder.save(uow)
    await uow.commit()
    return saved


async def _active_place(
    uow: UnitOfWorkProtocol, item_id: UUID, place_id: UUID
) -> ItemPlace | None:
    return next(
        (
            p
            for p in await uow.work_item_places.list_active()
            if p.item_id == item_id and p.place_id == place_id
        ),
        None,
    )


async def add_item_place(
    uow: UnitOfWorkProtocol, ctx: WriteContext, item_id: UUID, place_id: UUID
) -> ItemPlace:
    """Put an item at a place; an item already there keeps its record."""
    recorder = ChangeRecorder.start(ctx)
    await require_item(uow, item_id)
    place = await require_by_id(uow.places.get_by_id, place_id, "Place")
    existing = await _active_place(uow, item_id, place_id)
    if existing is not None:
        return existing
    recorder.record(ITEM_PLACES, item_id, "place", None, place.name)
    saved = await uow.work_item_places.save(
        ItemPlace(id=uuid4(), item_id=item_id, place_id=place.id)
    )
    await recorder.save(uow)
    await uow.commit()
    return saved


async def end_item_place(
    uow: UnitOfWorkProtocol, ctx: WriteContext, item_id: UUID, place_id: UUID
) -> None:
    """End an item's place; the change that ended it is kept on the record."""
    recorder = ChangeRecorder.start(ctx)
    existing = await _active_place(uow, item_id, place_id)
    if existing is None:
        return
    place = await uow.places.get_by_id(place_id)
    change = recorder.record(
        ITEM_PLACES, item_id, "place", place.name if place else None, None
    )
    await recorder.save(uow)
    await uow.work_item_places.save(
        evolve(existing, ended_change_id=change.id if change else None)
    )
    await uow.commit()
