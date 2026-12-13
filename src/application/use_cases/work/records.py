"""Parties, places, and phases: one record each, whatever items name them."""

from collections.abc import Mapping
from types import MappingProxyType
from uuid import UUID, uuid4

from src.application.use_cases._shared.command_validators import as_validation_error
from src.application.use_cases._shared.entity_lookup import require_by_id
from src.application.use_cases._shared.tracker_writes import (
    PARTIES,
    PHASES,
    PLACES,
    ChangeRecorder,
    WriteContext,
    built,
    patched,
    with_fields,
)
from src.domain.entities.work import (
    Party,
    PartyKind,
    Phase,
    Place,
    check_not_inside_itself,
)
from src.domain.exceptions import ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


async def _check_person(uow: UnitOfWorkProtocol, party: Party) -> None:
    """Raise NotFoundError when the party's person is not a person of the household,
    and ValidationError when another party already is that person."""
    if party.person_id is None:
        return
    await require_by_id(uow.persons.get_by_id, party.person_id, "Person")
    holder = next(
        (
            p
            for p in await uow.parties.list_all()
            if p.person_id == party.person_id and p.id != party.id
        ),
        None,
    )
    if holder is not None:
        raise ValidationError(
            f"{holder.name} ({holder.id}) is already that person: change that one"
        )


async def create_party(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    name: str,
    kind: PartyKind,
    fields: Mapping[str, object] = MappingProxyType({}),
) -> Party:
    """Add a party; record a change per field set."""
    recorder = ChangeRecorder.start(ctx)
    named = {"id": uuid4(), "name": name.strip(), "kind": kind}
    party = built(Party, **with_fields(named, fields))  # pyright: ignore[reportArgumentType]
    await _check_person(uow, party)
    saved = await uow.parties.save(party)
    recorder.record_entity(PARTIES, None, saved, saved.id)
    await recorder.save(uow)
    await uow.commit()
    return saved


async def update_party(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    party_id: UUID,
    changes: Mapping[str, object],
) -> Party:
    """Change a party's fields; record a change per field changed. A party cannot be a
    member of itself through the groups it is in."""
    recorder = ChangeRecorder.start(ctx)
    if "id" in changes:
        raise ValidationError("A party's id never changes")
    party = await require_by_id(uow.parties.get_by_id, party_id, "Party")
    updated = patched(party, changes)
    parents = {p.id: p.member_of_id for p in await uow.parties.list_all()}
    as_validation_error(
        check_not_inside_itself,
        updated.id,
        {**parents, updated.id: updated.member_of_id},
        "party",
    )
    await _check_person(uow, updated)
    saved = await uow.parties.save(updated)
    recorder.record_entity(PARTIES, party, saved, saved.id)
    await recorder.save(uow)
    await uow.commit()
    return saved


async def create_place(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    name: str,
    fields: Mapping[str, object] = MappingProxyType({}),
) -> Place:
    """Add a place, inside a place that exists; record a change per field set."""
    recorder = ChangeRecorder.start(ctx)
    named = {"id": uuid4(), "name": name.strip()}
    place = built(Place, **with_fields(named, fields))  # pyright: ignore[reportArgumentType]
    if place.part_of_id is not None:
        await require_by_id(uow.places.get_by_id, place.part_of_id, "Place")
    saved = await uow.places.save(place)
    recorder.record_entity(PLACES, None, saved, saved.id)
    await recorder.save(uow)
    await uow.commit()
    return saved


async def update_place(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    place_id: UUID,
    changes: Mapping[str, object],
) -> Place:
    """Change a place's fields. A place cannot sit inside itself through its parents."""
    recorder = ChangeRecorder.start(ctx)
    if "id" in changes:
        raise ValidationError("A place's id never changes")
    place = await require_by_id(uow.places.get_by_id, place_id, "Place")
    updated = patched(place, changes)
    parents = {p.id: p.part_of_id for p in await uow.places.list_all()}
    as_validation_error(
        check_not_inside_itself,
        updated.id,
        {**parents, updated.id: updated.part_of_id},
        "place",
    )
    saved = await uow.places.save(updated)
    recorder.record_entity(PLACES, place, saved, saved.id)
    await recorder.save(uow)
    await uow.commit()
    return saved


async def create_phase(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    name: str,
    position: int,
    fields: Mapping[str, object] = MappingProxyType({}),
) -> Phase:
    """Add a phase at a position; record a change per field set."""
    recorder = ChangeRecorder.start(ctx)
    named = {"id": uuid4(), "name": name.strip(), "position": position}
    phase = built(Phase, **with_fields(named, fields))  # pyright: ignore[reportArgumentType]
    saved = await uow.phases.save(phase)
    recorder.record_entity(PHASES, None, saved, saved.id)
    await recorder.save(uow)
    await uow.commit()
    return saved


async def update_phase(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    phase_id: UUID,
    changes: Mapping[str, object],
) -> Phase:
    """Change a phase's name, position, start, or end; record a change per field changed."""
    recorder = ChangeRecorder.start(ctx)
    if "id" in changes:
        raise ValidationError("A phase's id never changes")
    phase = await require_by_id(uow.phases.get_by_id, phase_id, "Phase")
    saved = await uow.phases.save(patched(phase, changes))
    recorder.record_entity(PHASES, phase, saved, saved.id)
    await recorder.save(uow)
    await uow.commit()
    return saved
