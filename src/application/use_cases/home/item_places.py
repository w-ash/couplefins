"""An item's places. None is ever deleted: an item's place ends by the change that
ended it."""

from uuid import UUID

from attrs import evolve

from src.application.use_cases._shared.entity_lookup import require_by_id
from src.application.use_cases._shared.home_writes import (
    ITEM_PLACE,
    ChangeRecorder,
    WriteContext,
    new_item_place,
    require_item,
)
from src.domain.entities.home import ItemPlace
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


async def _active_place(
    uow: UnitOfWorkProtocol, item_id: UUID, place_id: UUID
) -> ItemPlace | None:
    return next(
        (
            p
            for p in await uow.item_places.list_active()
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
    saved = await uow.item_places.save(new_item_place(recorder, item_id, place))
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
        ITEM_PLACE, item_id, "place", place.name if place else None, None
    )
    await recorder.save(uow)
    await uow.item_places.save(
        evolve(existing, ended_change_id=change.id if change else None)
    )
    await uow.commit()
