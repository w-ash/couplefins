"""The one write path of the work tracker.

Every tracker write goes through here: it checks the tracker is open (only the import
writes while it is closed), records one change per changed field with who, why, source,
and the value read (rule 8), and, for writes that change the graph, takes the advisory
lock and runs the loop check (rule 1).
"""

from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, date, datetime
from types import MappingProxyType
from typing import Final, cast
from uuid import UUID, uuid4

from attrs import asdict, define, evolve, field

from src.application.use_cases._shared.command_validators import as_validation_error
from src.application.use_cases._shared.entity_lookup import require_by_id
from src.application.use_cases.service_tokens import ServicePrincipal
from src.config.settings import get_settings
from src.domain.entities.work import (
    NOT_RECORDED,
    UNFINISHED_STATUSES,
    ActorKind,
    ChangeState,
    Channel,
    DateKind,
    ItemDate,
    ItemPlace,
    ItemStatus,
    ItemType,
    Pick,
    Place,
    TrackerChange,
    WorkItem,
    WorkLink,
    check_decider,
    check_fallback,
    check_parent,
    descendants,
    format_ref,
)
from src.domain.exceptions import (
    LoopError,
    TrackerClosedError,
    TrackerOpenError,
    ValidationError,
)
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.work_graph import loop_in
from src.domain.work_tiers import status_refusal, status_tier

ITEMS: Final = "work_items"
LINKS: Final = "work_links"
DATES: Final = "work_item_dates"
ITEM_PLACES: Final = "work_item_places"
PARTIES: Final = "parties"
PLACES: Final = "places"
PHASES: Final = "work_phases"
PRIORITY_LISTS: Final = "priority_lists"
CAPTURES: Final = "work_captures"
CAPTURE_NOT_YOURS: Final = "This capture is another person's"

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
    "miss_cost",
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
    """Who writes: a person, an agent acting for a person, the import, or the system.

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
    def importer(cls, token_name: str | None, role: str | None) -> Actor:
        return cls(kind="import", channel="import", token_name=token_name, role=role)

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


def require_open(ctx: WriteContext) -> None:
    """Refuse the import while the tracker is open, and every other write while it is
    closed: the import runs only in a closed window, and people and agents write only
    outside one."""
    is_open = get_settings().tracker.open
    if ctx.actor.kind == "import" and is_open:
        raise TrackerOpenError(
            "The work tracker is open: an import runs only while it is closed"
        )
    if ctx.actor.kind != "import" and not is_open:
        raise TrackerClosedError(
            "The work tracker is closed for the moment. Try again shortly."
        )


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
    changes: list[TrackerChange]

    @classmethod
    def start(cls, ctx: WriteContext) -> ChangeRecorder:
        require_open(ctx)
        return cls(ctx=ctx, changes=[])

    def record(  # ruff: ignore[too-many-arguments] (one change has these parts)
        self,
        table: str,
        record_id: UUID,
        field: str,
        old: object,
        new: object,
        *,
        value_read: str | None = None,
        state: ChangeState = "applied",
        reverses: UUID | None = None,
        at: datetime | None = None,
        why: str | None = None,
        source: str | None = None,
        force: bool = False,
        for_person: UUID | None = None,
    ) -> TrackerChange | None:
        """Record one field's change; nothing when the value is unchanged, unless forced.

        ``for_person`` holds the change for that person instead of the actor's.
        """
        old_text, new_text = as_text(old), as_text(new)
        if (
            old_text == new_text
            and state == "applied"
            and reverses is None
            and not force
        ):
            return None
        actor = self.ctx.actor
        change = TrackerChange(
            id=uuid4(),
            at=at or self.ctx.at,
            actor_kind=actor.kind,
            person_id=actor.person_id,
            for_person_id=for_person or actor.for_person_id,
            token_name=actor.token_name,
            role=actor.role,
            channel=actor.channel,
            record_table=table,
            record_id=record_id,
            field=field,
            value_read=value_read,
            old_value=old_text,
            new_value=new_text,
            why=why or self.ctx.why,
            source=source if source is not None else self.ctx.source,
            state=state,
            reverses_change_id=reverses,
            agent_label=actor.agent_label,
        )
        self.changes.append(change)
        return change

    def record_entity(
        self, table: str, before: object | None, after: object, record_id: UUID
    ) -> None:
        """One change per field that differs between two records of the same class.

        The id and the creation time are left out; an item's ref is recorded as ``W-<n>``.
        """
        old_values = _fields(before) if before is not None else {}
        for name, new in _fields(after).items():
            if name not in {"id", "created_at"}:
                self.record(table, record_id, name, old_values.get(name), new)

    async def save(self, uow: UnitOfWorkProtocol) -> None:
        """Save the changes recorded so far, and start a new list."""
        if self.changes:
            await uow.tracker_changes.add_batch(self.changes)
            self.changes = []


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


async def require_item(uow: UnitOfWorkProtocol, item_id: UUID) -> WorkItem:
    return await require_by_id(uow.work_items.get_by_id, item_id, "Item")


async def require_item_for_update(uow: UnitOfWorkProtocol, item_id: UUID) -> WorkItem:
    """The item, its row locked until the transaction ends."""
    return await require_by_id(uow.work_items.get_for_update, item_id, "Item")


async def check_item_parent(
    uow: UnitOfWorkProtocol,
    item_type: ItemType,
    parent_id: UUID | None,
    status: ItemStatus = "open",
) -> None:
    """The parent exists and suits the item (``check_parent``)."""
    parent = (
        await require_by_id(uow.work_items.get_by_id, parent_id, "Parent")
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
) -> WorkItem:
    """Save a new item with a new ref, under every rule, and record a change per field
    set. The caller saves the changes and commits."""
    check_updatable(command.fields)
    check_status_move(command.ctx.actor, command.type, None, command.status)
    await check_item_parent(uow, command.type, command.parent_id, command.status)
    pick: Pick | None = "one" if command.type == "decision" else None
    named = {
        "id": uuid4(),
        "ref": (await uow.work_items.next_refs(1))[0],
        "type": command.type,
        "title": command.title.strip(),
        "parent_id": command.parent_id,
        "status": command.status,
        "created_at": command.ctx.at,
    }
    item = built(
        WorkItem,
        **with_fields(named, {"pick": pick, **command.fields}),  # pyright: ignore[reportArgumentType]
    )
    await require_references(uow, item)
    saved = await uow.work_items.save(item)
    recorder.record_entity(ITEMS, None, saved, saved.id)
    return saved


async def check_no_loop(
    uow: UnitOfWorkProtocol,
    *,
    changed: Sequence[WorkItem] = (),
    added: Sequence[tuple[UUID, UUID]] = (),
) -> tuple[list[WorkItem], list[WorkLink]]:
    """Under the graph lock, refuse a write that would close a loop (rule 1).

    ``changed`` holds items not yet saved: new ones, ones with a new parent, or one
    just merged.
    ``added`` holds new (item, blocker) pairs. Return every item (``changed`` as
    given) and every active link, as read under the lock.
    """
    await uow.work_items.lock_graph()
    stored = await uow.work_items.list_all()
    links = await uow.work_links.list_active()
    by_id = {i.id: i for i in [*stored, *changed]}
    loop = loop_in(by_id, [*((x.item_id, x.blocker_id) for x in links), *added])
    if loop:
        names = [format_ref(by_id[i].ref) if i in by_id else str(i) for i in loop]
        raise LoopError(f"That would make a loop: {' -> '.join(names)}")
    return list(by_id.values()), links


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


def new_link(recorder: ChangeRecorder, item_id: UUID, blocker: WorkItem) -> WorkLink:
    """A new link by which ``blocker`` blocks the item, its change recorded. Save the
    change before the link: the link names it."""
    change = recorder.record(
        LINKS, item_id, "blocked_by", None, format_ref(blocker.ref)
    )
    return WorkLink(
        id=uuid4(),
        item_id=item_id,
        blocker_id=blocker.id,
        added_change_id=change.id if change else None,
        ended_change_id=None,
    )


def new_item_place(recorder: ChangeRecorder, item_id: UUID, place: Place) -> ItemPlace:
    """A new record of an item at a place, its change recorded."""
    recorder.record(ITEM_PLACES, item_id, "place", None, place.name)
    return ItemPlace(id=uuid4(), item_id=item_id, place_id=place.id)


async def _check_done(uow: UnitOfWorkProtocol, item: WorkItem) -> None:
    """An item is done only when nothing under it is still open."""
    items = await uow.work_items.list_all()
    open_under = sum(
        1 for k in descendants(item.id, items) if k.status in UNFINISHED_STATUSES
    )
    if open_under:
        raise ValidationError(
            f"{open_under} item(s) under this one are still open; finish or drop them first"
        )


async def require_references(uow: UnitOfWorkProtocol, item: WorkItem) -> None:
    """Raise ValidationError unless the item's fallback is one of its own options, its
    decider is a person of the household (``check_decider``), and its phase exists."""
    if item.phase_id is not None and await uow.phases.get_by_id(item.phase_id) is None:
        raise ValidationError("No such phase")
    if item.fallback_option_id is not None:
        option = await uow.work_items.get_by_id(item.fallback_option_id)
        as_validation_error(check_fallback, item, option)
    if item.decided_by is not None:
        persons = await uow.persons.get_all()
        as_validation_error(check_decider, item, [p.id for p in persons])


def check_status_move(
    actor: Actor, item_type: ItemType, old: ItemStatus | None, new: object
) -> None:
    """Raise ValidationError unless the writer may make this status move at once
    (``STATUS_MOVES``): an agent by an agent's tier, anyone else by a person's."""
    writer = "agent" if actor.kind == "agent" else "person"
    if status_tier(writer, item_type, old, new) != "apply":
        raise ValidationError(status_refusal(item_type, old, new))


def check_updatable(fields: Mapping[str, object]) -> None:
    """Raise ValidationError for a field a plain write may not set, and for a decider
    set to not recorded, which only the import sets."""
    bad = set(fields) - UPDATABLE
    if bad:
        raise ValidationError(f"Cannot change {', '.join(sorted(bad))} here")
    if fields.get("decided_by") == NOT_RECORDED:
        raise ValidationError(
            "Only the import records a decision's decider as not recorded"
        )


async def apply_item_changes(
    uow: UnitOfWorkProtocol,
    recorder: ChangeRecorder,
    item: WorkItem,
    changes: Mapping[str, object],
    expect: Mapping[str, str | None],
    reverses: Mapping[str, UUID] = MappingProxyType({}),
) -> WorkItem:
    """Apply plain field changes to a locked item, under every rule, and record them.

    ``reverses`` names, by field, the change each undoes.
    """
    check_updatable(changes)
    if "status" in changes:
        check_status_move(recorder.ctx.actor, item.type, item.status, changes["status"])
    updated = patched(item, changes)
    if updated.status == "done" and item.status != "done":
        await _check_done(uow, updated)
    await require_references(uow, updated)
    saved = await uow.work_items.save(updated)
    for name in changes:
        recorder.record(
            ITEMS,
            item.id,
            name,
            field_value(item, name),
            field_value(saved, name),
            value_read=expect.get(name),
            reverses=reverses.get(name),
        )
    return saved
