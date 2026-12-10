"""Parties and places: one record each, whatever items name them."""

from collections.abc import Mapping
from uuid import UUID, uuid4

from attrs import define

from src.application.use_cases._shared.tracker_writes import (
    PARTIES,
    PLACES,
    ChangeRecorder,
    WriteContext,
    patched,
)
from src.domain.entities.work import Party, PartyKind, Place
from src.domain.exceptions import NotFoundError, ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


@define(frozen=True, slots=True)
class CreatePartyCommand:
    name: str
    kind: PartyKind
    ctx: WriteContext
    fields: Mapping[str, object] = {}


@define(slots=True)
class CreatePartyUseCase:
    async def execute(
        self, command: CreatePartyCommand, uow: UnitOfWorkProtocol
    ) -> Party:
        recorder = ChangeRecorder.start(command.ctx)
        try:
            party = Party(
                id=uuid4(),
                name=command.name.strip(),
                kind=command.kind,
                **command.fields,  # pyright: ignore[reportArgumentType]
            )
        except (TypeError, ValueError) as e:
            raise ValidationError(str(e)) from e
        async with uow:
            saved = await uow.parties.save(party)
            recorder.record_entity(PARTIES, None, saved, saved.id)
            await recorder.save(uow)
            await uow.commit()
            return saved


@define(frozen=True, slots=True)
class UpdatePartyCommand:
    party_id: UUID
    changes: Mapping[str, object]
    ctx: WriteContext


@define(slots=True)
class UpdatePartyUseCase:
    async def execute(
        self, command: UpdatePartyCommand, uow: UnitOfWorkProtocol
    ) -> Party:
        recorder = ChangeRecorder.start(command.ctx)
        if "id" in command.changes:
            raise ValidationError("A party's id never changes")
        async with uow:
            party = await uow.parties.get_by_id(command.party_id)
            if party is None:
                raise NotFoundError(f"Party {command.party_id} not found")
            saved = await uow.parties.save(patched(party, command.changes))
            recorder.record_entity(PARTIES, party, saved, saved.id)
            await recorder.save(uow)
            await uow.commit()
            return saved


@define(frozen=True, slots=True)
class CreatePlaceCommand:
    name: str
    ctx: WriteContext
    fields: Mapping[str, object] = {}


@define(slots=True)
class CreatePlaceUseCase:
    async def execute(
        self, command: CreatePlaceCommand, uow: UnitOfWorkProtocol
    ) -> Place:
        recorder = ChangeRecorder.start(command.ctx)
        try:
            place = Place(
                id=uuid4(),
                name=command.name.strip(),
                **command.fields,  # pyright: ignore[reportArgumentType]
            )
        except (TypeError, ValueError) as e:
            raise ValidationError(str(e)) from e
        async with uow:
            if (
                place.part_of_id is not None
                and await uow.places.get_by_id(place.part_of_id) is None
            ):
                raise NotFoundError(f"Place {place.part_of_id} not found")
            saved = await uow.places.save(place)
            recorder.record_entity(PLACES, None, saved, saved.id)
            await recorder.save(uow)
            await uow.commit()
            return saved


@define(frozen=True, slots=True)
class UpdatePlaceCommand:
    place_id: UUID
    changes: Mapping[str, object]
    ctx: WriteContext


@define(slots=True)
class UpdatePlaceUseCase:
    async def execute(
        self, command: UpdatePlaceCommand, uow: UnitOfWorkProtocol
    ) -> Place:
        recorder = ChangeRecorder.start(command.ctx)
        if "id" in command.changes:
            raise ValidationError("A place's id never changes")
        async with uow:
            place = await uow.places.get_by_id(command.place_id)
            if place is None:
                raise NotFoundError(f"Place {command.place_id} not found")
            updated = patched(place, command.changes)
            # A place cannot sit inside itself through its parents.
            seen = {updated.id}
            parent = updated.part_of_id
            while parent is not None:
                if parent in seen:
                    raise ValidationError("A place cannot be inside itself")
                seen.add(parent)
                found = await uow.places.get_by_id(parent)
                parent = found.part_of_id if found else None
            saved = await uow.places.save(updated)
            recorder.record_entity(PLACES, place, saved, saved.id)
            await recorder.save(uow)
            await uow.commit()
            return saved
