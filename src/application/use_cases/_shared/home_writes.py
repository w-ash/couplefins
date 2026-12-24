"""The one write path of the home records.

Every home write goes through here: it records one change per changed field with
who, why, source, and the value read (rule 8), and, for writes that change the graph, takes the advisory
lock and runs the loop check (rule 1). A write that puts an item in a group, or at a
place in one, goes through ``place``, which keeps every group numbered from 0 with no
gap; the items that shift get a new number and no change.
"""

from collections.abc import Callable, Container, Iterable, Mapping, Sequence
from datetime import UTC, date, datetime
from types import MappingProxyType
from typing import Final, cast
from uuid import UUID, uuid4

from attrs import asdict, define, evolve, field

from src.application.use_cases._shared.command_validators import as_validation_error
from src.application.use_cases._shared.entity_lookup import require_by_id
from src.application.use_cases.service_tokens import ServicePrincipal
from src.domain.entities.home import (
    NOT_RECORDED,
    ActorKind,
    Blocker,
    Change,
    Channel,
    DateKind,
    Item,
    ItemDate,
    ItemPlace,
    ItemStatus,
    ItemType,
    Party,
    Pick,
    Place,
    check_decider,
    check_fallback,
    check_parent,
    descendants,
    format_ref,
)
from src.domain.exceptions import (
    LoopError,
    ValidationError,
)
from src.domain.home_graph import loop_in
from src.domain.home_order import group_of, members, numbered, placed
from src.domain.home_tiers import done_refusal, may_move, status_refusal
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol

ITEM: Final = "item"
BLOCKER: Final = "blocker"
ITEM_DATE: Final = "item_date"
ITEM_PLACE: Final = "item_place"
PARTY: Final = "party"
PLACE: Final = "place"
PHASE: Final = "phase"
CAPTURE: Final = "capture"
CAPTURE_NOT_YOURS: Final = "This capture is another person's"

# The fields of an item, and of a party, that name a party.
ITEM_PARTY_FIELDS: Final = (
    "doer_party_id",
    "waiting_on_party_id",
    "firm_due_set_by_party_id",
)
PARTY_PARTY_FIELDS: Final = ("member_of_id", "reach_by_id", "referred_by_id")
# The fields of an item that a plain update may change and that place it.
ITEM_ORDER_FIELDS: Final = ("phase_id", "priority", "position")

# Fields a plain update may change. Type and parent move with move_item, merging with
# merge_items, and a decision's choice with choose_options.
UPDATABLE: Final = frozenset({
    "title",
    "status",
    "owner_person_id",
    "doer_party_id",
    "waiting_on_party_id",
    "asked_on",
    "expect_by",
    "target",
    "firm_due",
    "firm_due_set_by_party_id",
    "lead_time_days",
    "area_key",
    "shared_with",
    "notes",
    "pick",
    "decided_by",
    "outcome",
    "fallback_option_id",
    "replaces_id",
    "phase_id",
    "priority",
    "position",
})


@define(frozen=True, slots=True)
class Actor:
    """Who writes: a person, an agent acting for a person, or the system. The change
    log also holds the changes of the import of v1.17 (actor kind ``import``).

    ``agent_label`` is the label an agent sends with its write: self-declared, so it
    tells apart agents that share a token but is not proof of who wrote.
    """

    kind: ActorKind
    channel: Channel
    person_id: UUID | None = None
    for_person_id: UUID | None = None
    token_name: str | None = None
    role: str | None = None
    agent_label: str | None = None

    @classmethod
    def person(cls, person_id: UUID, channel: Channel = "web") -> Actor:
        return cls(kind="person", channel=channel, person_id=person_id)

    @classmethod
    def agent(cls, principal: ServicePrincipal, label: str | None) -> Actor:
        return cls(
            kind="agent",
            channel="mcp",
            for_person_id=principal.for_person_id,
            token_name=principal.name,
            role=principal.role,
            agent_label=label,
        )


@define(frozen=True, slots=True)
class WriteContext:
    actor: Actor
    why: str
    source: str | None = None
    # One time for every change of one write.
    at: datetime = field(factory=lambda: datetime.now(UTC))

    def __attrs_post_init__(self) -> None:
        if not self.why.strip():
            raise ValidationError("Say why: every change records a reason")
        if self.actor.kind == "agent" and not (self.source or "").strip():
            raise ValidationError("An agent's change names its source")


def as_text(value: object) -> str | None:
    """A field value as the change log stores it."""
    match value:
        case None:
            return None
        case datetime() | date():
            return value.isoformat()
        case tuple() | list():
            return "\n".join(str(v) for v in value)  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
        case _:
            return str(value)


@define(slots=True)
class ChangeRecorder:
    """Collects the changes of one write and saves them together."""

    ctx: WriteContext
    changes: list[Change]

    @classmethod
    def start(cls, ctx: WriteContext) -> ChangeRecorder:
        return cls(ctx=ctx, changes=[])

    def record(  # ruff: ignore[too-many-parameters] (one change has these parts)
        self,
        kind: str,
        record_id: UUID,
        field: str,
        old: object,
        new: object,
        *,
        value_read: str | None = None,
        reverses: UUID | None = None,
        at: datetime | None = None,
        why: str | None = None,
        source: str | None = None,
        force: bool = False,
    ) -> Change | None:
        """Record one field's change; nothing when the value is unchanged, unless forced."""
        old_text, new_text = as_text(old), as_text(new)
        if old_text == new_text and reverses is None and not force:
            return None
        actor = self.ctx.actor
        change = Change(
            id=uuid4(),
            at=at or self.ctx.at,
            actor_kind=actor.kind,
            person_id=actor.person_id,
            for_person_id=actor.for_person_id,
            token_name=actor.token_name,
            role=actor.role,
            channel=actor.channel,
            record_kind=kind,
            record_id=record_id,
            field=field,
            value_read=value_read,
            old_value=old_text,
            new_value=new_text,
            why=why or self.ctx.why,
            source=source if source is not None else self.ctx.source,
            state="applied",
            reverses_change_id=reverses,
            agent_label=actor.agent_label,
        )
        self.changes.append(change)
        return change

    def record_entity(
        self, kind: str, before: object | None, after: object, record_id: UUID
    ) -> None:
        """One change per field that differs between two records of the same class.

        The id and the creation time are left out; an item's ref is recorded as ``W-<n>``.
        """
        old_values = _fields(before) if before is not None else {}
        for name, new in _fields(after).items():
            if name not in {"id", "created_at"}:
                self.record(kind, record_id, name, old_values.get(name), new)

    async def save(self, uow: UnitOfWorkProtocol) -> Change | None:
        """Save the changes recorded so far, and start a new list. Return the first of
        them, which an undo of the write names."""
        if not self.changes:
            return None
        first = self.changes[0]
        await uow.changes.add_batch(self.changes)
        self.changes = []
        return first


def _fields(record: object) -> dict[str, object]:
    """A record's fields by name, an item's ref as ``W-<n>``."""
    found = cast(dict[str, object], asdict(record, recurse=False))  # pyright: ignore[reportArgumentType]
    if "ref" in found:
        found["ref"] = format_ref(cast(int, found["ref"]))
    return found


def field_value(record: object, name: str) -> object:
    return cast(object, getattr(record, name))


def built[**P, R](make: Callable[P, R], /, *args: P.args, **kwargs: P.kwargs) -> R:
    """Build a record; an unknown field or a broken rule becomes a ValidationError."""
    try:
        return make(*args, **kwargs)
    except (TypeError, ValueError) as e:
        raise ValidationError(str(e)) from e


def with_fields(
    named: Mapping[str, object], fields: Mapping[str, object]
) -> dict[str, object]:
    """A new record's named values and its fields bag as one mapping.

    Raise ValidationError when the bag repeats a named value.
    """
    twice = sorted(named.keys() & fields.keys())
    if twice:
        raise ValidationError(
            f"Give {', '.join(twice)} once: beside fields or in them, not both"
        )
    return {**named, **fields}


def patched[T](record: T, patch: Mapping[str, object]) -> T:
    """``record`` with ``patch`` applied; a broken rule becomes a ValidationError."""
    return built(evolve, record, **patch)  # pyright: ignore[reportArgumentType]


async def require_item(uow: UnitOfWorkProtocol, item_id: UUID) -> Item:
    return await require_by_id(uow.items.get_by_id, item_id, "Item")


async def require_item_for_update(uow: UnitOfWorkProtocol, item_id: UUID) -> Item:
    """The item, its row locked until the transaction ends."""
    return await require_by_id(uow.items.get_for_update, item_id, "Item")


async def check_item_parent(
    uow: UnitOfWorkProtocol,
    item_type: ItemType,
    parent_id: UUID | None,
    status: ItemStatus = "open",
) -> None:
    """The parent exists and suits the item (``check_parent``)."""
    parent = (
        await require_by_id(uow.items.get_by_id, parent_id, "Parent")
        if parent_id
        else None
    )
    as_validation_error(check_parent, item_type, parent, status)


@define(frozen=True, slots=True)
class CreateItemCommand:
    type: ItemType
    title: str
    parent_id: UUID | None
    ctx: WriteContext
    status: ItemStatus = "open"
    fields: Mapping[str, object] = {}


async def insert_item(
    uow: UnitOfWorkProtocol, recorder: ChangeRecorder, command: CreateItemCommand
) -> Item:
    """Save a new item with a new ref, under every rule, and record a change per field
    set. The caller saves the changes and commits."""
    await lock_order(uow)
    check_updatable(command.fields)
    check_status_move(command.type, None, command.status)
    await check_item_parent(uow, command.type, command.parent_id, command.status)
    pick: Pick | None = "one" if command.type == "decision" else None
    named = {
        "id": uuid4(),
        "ref": (await uow.items.next_refs(1))[0],
        "type": command.type,
        "title": command.title.strip(),
        "parent_id": command.parent_id,
        "status": command.status,
        "created_at": command.ctx.at,
    }
    item = built(
        Item,
        **with_fields(named, {"pick": pick, **command.fields}),  # pyright: ignore[reportArgumentType]
    )
    await require_references(uow, item)
    await check_parties_live(uow, parties_named(item, ITEM_PARTY_FIELDS))
    saved = await place(uow, None, item, command.fields)
    recorder.record_entity(ITEM, None, saved, saved.id)
    return saved


async def lock_order(uow: UnitOfWorkProtocol) -> None:
    """Take the party names' lock, then the graph's, until the transaction ends. A write
    that places an item, moves it, or merges it takes them before it reads or locks an
    item: such writes run one at a time, and none waits for a party merge with a row
    locked."""
    await uow.parties.lock_names()
    await uow.items.lock_graph()


async def place(
    uow: UnitOfWorkProtocol, before: Item | None, item: Item, named: Container[str]
) -> Item:
    """Save the item at its place in its group, under ``lock_order``, and number the
    items that shift in that group and in the one it left.

    ``before`` is the item as stored, None for a new one, and ``named`` the fields the
    write names. With ``position`` among them, the item goes to that place (None, or one
    past the end, is last). Else it stays where it is, or goes last in a new group.
    """
    group = group_of(item)
    left = group_of(before) if before else None
    stored = await uow.items.list_all()
    order = members(group, stored)
    if "position" in named or left != group:
        order = placed(order, item.id, item.position if "position" in named else None)
    orders = [order]
    if left is not None and left != group:
        orders.append([i for i in members(left, stored) if i != item.id])
    saved = await uow.items.save(evolve(item, position=order.index(item.id)))
    positions = {i.id: i.position for i in stored} | {item.id: saved.position}
    shifted = {i: n for o in orders for i, n in numbered(o, positions).items()}
    if shifted:
        await uow.items.set_positions(shifted)
    return saved


async def check_no_loop(
    uow: UnitOfWorkProtocol,
    *,
    changed: Sequence[Item] = (),
    added: Sequence[tuple[UUID, UUID]] = (),
) -> tuple[list[Item], list[Blocker]]:
    """Under the graph lock, refuse a write that would close a loop (rule 1).

    ``changed`` holds items not yet saved: new ones, ones with a new parent, or one
    just merged.
    ``added`` holds new (item, blocker) pairs. Return every item (``changed`` as
    given) and every active blocker, as read under the lock.
    """
    await uow.items.lock_graph()
    stored = await uow.items.list_all()
    blockers = await uow.item_blockers.list_active()
    by_id = {i.id: i for i in [*stored, *changed]}
    loop = loop_in(by_id, [*((x.item_id, x.blocker_id) for x in blockers), *added])
    if loop:
        names = [format_ref(by_id[i].ref) if i in by_id else str(i) for i in loop]
        raise LoopError(f"That would make a loop: {' -> '.join(names)}")
    return list(by_id.values()), blockers


def new_date(
    item_id: UUID,
    kind: DateKind,
    value: date | None,
    source: str,
    confirmed: date | None,
) -> ItemDate:
    return ItemDate(
        id=uuid4(),
        item_id=item_id,
        kind=kind,
        value=value,
        source=source,
        confirmed_on=confirmed,
    )


def new_blocker(
    recorder: ChangeRecorder, item_id: UUID, blocking_item: Item
) -> Blocker:
    """A new blocker by which ``blocking_item`` blocks the item, its change recorded.
    Save the change before the blocker: the blocker names it."""
    change = recorder.record(
        BLOCKER, item_id, "blocked_by", None, format_ref(blocking_item.ref)
    )
    return Blocker(
        id=uuid4(),
        item_id=item_id,
        blocker_id=blocking_item.id,
        added_change_id=change.id if change else None,
        ended_change_id=None,
    )


def new_item_place(recorder: ChangeRecorder, item_id: UUID, place: Place) -> ItemPlace:
    """A new record of an item at a place, its change recorded."""
    recorder.record(ITEM_PLACE, item_id, "place", None, place.name)
    return ItemPlace(id=uuid4(), item_id=item_id, place_id=place.id)


async def _check_done(uow: UnitOfWorkProtocol, item: Item) -> None:
    """Raise ValidationError unless the item may be done (``done_refusal``)."""
    refusal = done_refusal(descendants(item.id, await uow.items.list_all()))
    if refusal is not None:
        raise ValidationError(refusal)


def parties_named(record: Item | Party, fields: Iterable[str]) -> list[UUID]:
    """The parties the record names in these fields."""
    values = (field_value(record, f) for f in fields)
    return [v for v in values if isinstance(v, UUID)]


async def standing_party(uow: UnitOfWorkProtocol, party_id: UUID) -> Party | None:
    """The party that stands for this one now: the one it was merged into, through every
    merge, else itself. No party merges from here until the transaction ends."""
    await uow.parties.lock_names()
    party = await uow.parties.get_by_id(party_id)
    while party is not None and party.merged_into_id is not None:
        party = await uow.parties.get_by_id(party.merged_into_id)
    return party


async def check_parties_live(
    uow: UnitOfWorkProtocol, party_ids: Iterable[UUID]
) -> None:
    """Raise ValidationError when one of the parties was merged into another, naming
    the party that stands for it now."""
    for party_id in dict.fromkeys(party_ids):
        kept = await standing_party(uow, party_id)
        merged = await uow.parties.get_by_id(party_id)
        if merged is not None and kept is not None and kept.id != merged.id:
            raise ValidationError(
                f"{merged.name} was merged into {kept.name}: use that one ({kept.id})"
            )


async def require_references(uow: UnitOfWorkProtocol, item: Item) -> None:
    """Raise ValidationError unless the item's fallback is one of its own options, its
    decider is a person of the household (``check_decider``), and its phase exists."""
    if item.phase_id is not None and await uow.phases.get_by_id(item.phase_id) is None:
        raise ValidationError("No such phase")
    if item.fallback_option_id is not None:
        option = await uow.items.get_by_id(item.fallback_option_id)
        as_validation_error(check_fallback, item, option)
    if item.decided_by is not None:
        persons = await uow.persons.get_all()
        as_validation_error(check_decider, item, [p.id for p in persons])


def check_status_move(item_type: ItemType, old: ItemStatus | None, new: object) -> None:
    """Raise ValidationError unless a plain write may make this status move
    (``STATUS_MOVES``), the same for every writer."""
    if not may_move(item_type, old, new):
        raise ValidationError(status_refusal(item_type, old, new))


def check_updatable(fields: Mapping[str, object]) -> None:
    """Raise ValidationError for a field a plain write may not set, and for a decider
    set to not recorded, which only the import of v1.17 set."""
    bad = set(fields) - UPDATABLE
    if bad:
        raise ValidationError(f"Cannot change {', '.join(sorted(bad))} here")
    if fields.get("decided_by") == NOT_RECORDED:
        raise ValidationError(
            "A decider is recorded as not recorded only on decisions imported in v1.17"
        )


async def apply_item_changes(
    uow: UnitOfWorkProtocol,
    recorder: ChangeRecorder,
    item: Item,
    changes: Mapping[str, object],
    expect: Mapping[str, str | None],
    reverses: Mapping[str, UUID] = MappingProxyType({}),
) -> Item:
    """Apply plain field changes to a locked item, under every rule, and record them.

    ``reverses`` names, by field, the change each undoes.
    """
    check_updatable(changes)
    if "status" in changes:
        check_status_move(item.type, item.status, changes["status"])
    updated = patched(item, changes)
    if updated.status != item.status:
        await check_item_parent(uow, updated.type, updated.parent_id, updated.status)
    if updated.status == "done" and item.status != "done":
        await _check_done(uow, updated)
    await require_references(uow, updated)
    named = [f for f in ITEM_PARTY_FIELDS if f in changes]
    await check_parties_live(uow, parties_named(updated, named))
    saved = (
        await place(uow, item, updated, changes)
        if changes.keys() & set(ITEM_ORDER_FIELDS)
        else await uow.items.save(updated)
    )
    record_fields(recorder, item, saved, changes, expect, reverses)
    return saved


def record_fields(
    recorder: ChangeRecorder,
    item: Item,
    saved: Item,
    names: Iterable[str],
    expect: Mapping[str, str | None] = MappingProxyType({}),
    reverses: Mapping[str, UUID] = MappingProxyType({}),
) -> None:
    """Record the change of each named field from ``item`` to ``saved``, and of its
    position. An item in a new group gets a position change even when the number is the
    same, so that an undo knows its old place."""
    regrouped = group_of(item) != group_of(saved)
    for name in dict.fromkeys((*names, "position")):
        recorder.record(
            ITEM,
            item.id,
            name,
            field_value(item, name),
            field_value(saved, name),
            value_read=expect.get(name),
            reverses=reverses.get(name),
            force=regrouped and name == "position",
        )
