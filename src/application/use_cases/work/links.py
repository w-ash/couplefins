"""Blocked-by links, an item's dates, and an item's places. None is ever deleted:
a link or a place ends by the change that ended it, and a date is cleared to null."""

from datetime import date
from uuid import UUID, uuid4

from attrs import define, evolve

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
from src.domain.exceptions import NotFoundError, ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


@define(frozen=True, slots=True)
class AddLinkCommand:
    item_id: UUID
    blocker_id: UUID
    ctx: WriteContext


@define(slots=True)
class AddLinkUseCase:
    async def execute(
        self, command: AddLinkCommand, uow: UnitOfWorkProtocol
    ) -> WorkLink:
        """``blocker`` blocks ``item``. Refused when it would close a loop (rule 1)."""
        recorder = ChangeRecorder.start(command.ctx)
        if command.item_id == command.blocker_id:
            raise ValidationError("An item cannot block itself")
        async with uow:
            item = await require_item(uow, command.item_id)
            blocker = await require_item(uow, command.blocker_id)
            await check_no_loop(uow, added=[(item.id, blocker.id)])
            active = await uow.work_links.list_active()
            existing = next(
                (
                    x
                    for x in active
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


@define(frozen=True, slots=True)
class EndLinkCommand:
    link_id: UUID
    ctx: WriteContext


@define(slots=True)
class EndLinkUseCase:
    async def execute(
        self, command: EndLinkCommand, uow: UnitOfWorkProtocol
    ) -> WorkLink:
        recorder = ChangeRecorder.start(command.ctx)
        async with uow:
            link = await uow.work_links.get_by_id(command.link_id)
            if link is None:
                raise NotFoundError(f"Link {command.link_id} not found")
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


@define(slots=True)
class SetDateUseCase:
    async def execute(
        self, command: SetDateCommand, uow: UnitOfWorkProtocol
    ) -> ItemDate:
        """Set, move, confirm, or clear one of an item's dates, with its source."""
        recorder = ChangeRecorder.start(command.ctx)
        async with uow:
            await require_item(uow, command.item_id)
            current = next(
                (
                    d
                    for d in await uow.work_dates.list_for(command.item_id)
                    if d.kind == command.kind
                ),
                None,
            )
            confirmed = command.confirmed_on or command.ctx.when.date()
            updated = (
                evolve(
                    current,
                    value=command.value,
                    source=command.source,
                    confirmed_on=confirmed,
                )
                if current is not None
                else new_date(
                    command.item_id,
                    command.kind,
                    command.value,
                    command.source,
                    confirmed,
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


@define(frozen=True, slots=True)
class ItemPlaceCommand:
    item_id: UUID
    place_id: UUID
    ctx: WriteContext


@define(slots=True)
class AddItemPlaceUseCase:
    async def execute(
        self, command: ItemPlaceCommand, uow: UnitOfWorkProtocol
    ) -> ItemPlace:
        recorder = ChangeRecorder.start(command.ctx)
        async with uow:
            await require_item(uow, command.item_id)
            place = await uow.places.get_by_id(command.place_id)
            if place is None:
                raise NotFoundError(f"Place {command.place_id} not found")
            active = await uow.work_item_places.list_active()
            existing = next(
                (
                    p
                    for p in active
                    if p.item_id == command.item_id and p.place_id == place.id
                ),
                None,
            )
            if existing is not None:
                return existing
            recorder.record(ITEM_PLACES, command.item_id, "place", None, place.name)
            saved = await uow.work_item_places.save(
                ItemPlace(id=uuid4(), item_id=command.item_id, place_id=place.id)
            )
            await recorder.save(uow)
            await uow.commit()
            return saved


@define(slots=True)
class EndItemPlaceUseCase:
    async def execute(self, command: ItemPlaceCommand, uow: UnitOfWorkProtocol) -> None:
        recorder = ChangeRecorder.start(command.ctx)
        async with uow:
            active = await uow.work_item_places.list_active()
            existing = next(
                (
                    p
                    for p in active
                    if p.item_id == command.item_id and p.place_id == command.place_id
                ),
                None,
            )
            if existing is None:
                return
            place = await uow.places.get_by_id(command.place_id)
            change = recorder.record(
                ITEM_PLACES,
                command.item_id,
                "place",
                place.name if place else None,
                None,
            )
            await recorder.save(uow)
            await uow.work_item_places.save(
                evolve(existing, ended_change_id=change.id if change else None)
            )
            await uow.commit()
