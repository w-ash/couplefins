"""Parties, places, and phases: one record each, whatever items name them."""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final
from uuid import UUID, uuid4

from attrs import define

from src.application.use_cases._shared.command_validators import as_validation_error
from src.application.use_cases._shared.entity_lookup import require_by_id
from src.application.use_cases._shared.home_writes import (
    ITEM,
    ITEM_PARTY_FIELDS,
    PARTY,
    PARTY_PARTY_FIELDS,
    PHASE,
    PLACE,
    ChangeRecorder,
    WriteContext,
    built,
    check_parties_live,
    field_value,
    parties_named,
    patched,
    require_item_for_update,
    with_fields,
)
from src.domain.entities.home import (
    Change,
    Item,
    Party,
    PartyKind,
    Phase,
    Place,
    check_not_inside_itself,
    fold_name,
    names_of,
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
    await check_parties_live(uow, parties_named(party, PARTY_PARTY_FIELDS))
    await _check_person(uow, party)
    saved = await uow.parties.save(party)
    recorder.record_entity(PARTY, None, saved, saved.id)
    await recorder.save(uow)
    await uow.commit()
    return saved


async def update_party(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    party_id: UUID,
    changes: Mapping[str, object],
) -> tuple[Party, Change | None]:
    """Change a party's fields; record a change per field changed. A party cannot be a
    member of itself through the groups it is in. Return the party and the write's first
    change, as ``items.update_item`` does."""
    recorder = ChangeRecorder.start(ctx)
    if "id" in changes:
        raise ValidationError("A party's id never changes")
    await check_parties_live(uow, [party_id])
    party = await require_by_id(uow.parties.get_by_id, party_id, "Party")
    updated = patched(party, changes)
    named = [f for f in PARTY_PARTY_FIELDS if f in changes]
    await check_parties_live(uow, parties_named(updated, named))
    parents = {p.id: p.member_of_id for p in await uow.parties.list_all()}
    as_validation_error(
        check_not_inside_itself,
        updated.id,
        {**parents, updated.id: updated.member_of_id},
        "party",
    )
    await _check_person(uow, updated)
    saved = await uow.parties.save(updated)
    recorder.record_entity(PARTY, party, saved, saved.id)
    first = await recorder.save(uow)
    await uow.commit()
    return saved, first


@define(frozen=True, slots=True)
class PartyMerge:
    """A merge as it was written: the party kept, the duplicate retired, each item and
    party that named the duplicate with the fields moved, and each field both held with
    another value, as (the value kept, the duplicate's)."""

    kept: Party
    merged: Party
    items: tuple[tuple[Item, tuple[str, ...]], ...]
    parties: tuple[tuple[Party, tuple[str, ...]], ...]
    differed: Mapping[str, tuple[object, object]]


# The fields a kept party takes from its duplicate where it holds nothing.
_FILLED: Final = (*PARTY_PARTY_FIELDS, "trade", "license", "person_id")


def _plan_kept(
    kept: Party, duplicate: Party
) -> tuple[Party, dict[str, tuple[object, object]]]:
    """The kept party as the merge leaves it, and the fields where the two differ. The
    kept party's value wins; a link from one of the two to the other is no value."""
    pair = {kept.id, duplicate.id}

    def held(party: Party, name: str) -> object:
        value = field_value(party, name)
        return None if value in pair else value or None

    values = {f: (held(kept, f), held(duplicate, f)) for f in _FILLED}
    names = {fold_name(n): n for n in (duplicate.name, *duplicate.other_names)}
    new_names = (n for folded, n in names.items() if folded not in names_of(kept))
    planned = patched(
        kept,
        {
            **{f: own or other for f, (own, other) in values.items()},
            "other_names": (*kept.other_names, *new_names),
        },
    )
    values["kind"] = (kept.kind, duplicate.kind)
    return planned, {
        f: (own, other)
        for f, (own, other) in values.items()
        if own and other and own != other
    }


async def merge_parties(
    uow: UnitOfWorkProtocol, ctx: WriteContext, duplicate_id: UUID, kept_id: UUID
) -> PartyMerge:
    """Retire the duplicate: everything that names it names the kept party, which takes
    its names as other names and its value for each field the kept party lacks.

    Raise ValidationError for a party merged already, two parties that are each a
    person of the household, and a group that would be inside itself.
    """
    recorder = ChangeRecorder.start(ctx)
    await check_parties_live(uow, [duplicate_id, kept_id])
    duplicate = await require_by_id(uow.parties.get_by_id, duplicate_id, "Party")
    kept = await require_by_id(uow.parties.get_by_id, kept_id, "Party")
    if duplicate.person_id and kept.person_id:
        raise ValidationError(
            f"{duplicate.name} and {kept.name} are two people of the household"
        )
    planned, differed = _plan_kept(kept, duplicate)
    merged = patched(duplicate, {"merged_into_id": kept.id, "person_id": None})
    moved: list[tuple[Party, Party, tuple[str, ...]]] = []
    stored = await uow.parties.list_all()
    for party in stored:
        fields = _naming(party, PARTY_PARTY_FIELDS, duplicate.id)
        if fields and party.id not in {kept.id, duplicate.id}:
            moved.append((
                party,
                patched(party, dict.fromkeys(fields, kept.id)),
                fields,
            ))
    after = {p.id: p for p in [*stored, *(m[1] for m in moved), merged, planned]}
    as_validation_error(
        check_not_inside_itself,
        kept.id,
        {p.id: p.member_of_id for p in after.values()},
        "party",
    )
    # The duplicate first: one party at a time is a person of the household.
    pairs = [(duplicate, merged), (kept, planned), *((m[0], m[1]) for m in moved)]
    for before, changed in pairs:
        recorder.record_entity(
            PARTY, before, await uow.parties.save(changed), before.id
        )
    items: list[tuple[Item, tuple[str, ...]]] = []
    for item in await uow.items.list_all():
        if not _naming(item, ITEM_PARTY_FIELDS, duplicate.id):
            continue
        locked = await require_item_for_update(uow, item.id)
        fields = _naming(locked, ITEM_PARTY_FIELDS, duplicate.id)
        # Only who it names changes: no other rule of the item is checked again.
        saved = await uow.items.save(patched(locked, dict.fromkeys(fields, kept.id)))
        recorder.record_entity(ITEM, locked, saved, saved.id)
        items.append((saved, fields))
    await recorder.save(uow)
    await uow.commit()
    return PartyMerge(
        planned, merged, tuple(items), tuple((p, f) for _, p, f in moved), differed
    )


def _naming(
    record: Item | Party, fields: tuple[str, ...], party_id: UUID
) -> tuple[str, ...]:
    """The fields of ``fields`` in which the record names the party."""
    return tuple(f for f in fields if field_value(record, f) == party_id)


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
    recorder.record_entity(PLACE, None, saved, saved.id)
    await recorder.save(uow)
    await uow.commit()
    return saved


async def update_place(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    place_id: UUID,
    changes: Mapping[str, object],
) -> tuple[Place, Change | None]:
    """Change a place's fields. A place cannot sit inside itself through its parents.
    Return the place and the write's first change, as ``items.update_item`` does."""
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
    recorder.record_entity(PLACE, place, saved, saved.id)
    first = await recorder.save(uow)
    await uow.commit()
    return saved, first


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
    recorder.record_entity(PHASE, None, saved, saved.id)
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
    recorder.record_entity(PHASE, phase, saved, saved.id)
    await recorder.save(uow)
    await uow.commit()
    return saved
