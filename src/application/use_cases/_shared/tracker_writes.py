"""The one write path of the work tracker.

Every tracker write goes through here: it checks the tracker is open (only the import
writes while it is closed), records one change per changed field with who, why, source,
and the value read (rule 8), and, for writes that change the graph, takes the advisory
lock and runs the loop check (rule 1).
"""

from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, date, datetime
from itertools import starmap
from typing import Final, cast
from uuid import UUID, uuid4

from attrs import asdict, define, evolve, field

from src.application.use_cases._shared.entity_lookup import require_by_id
from src.config.settings import get_settings
from src.domain.entities.work import (
    ActorKind,
    ChangeState,
    Channel,
    ItemDate,
    TrackerChange,
    WorkItem,
    format_ref,
)
from src.domain.exceptions import (
    LoopError,
    TrackerClosedError,
    ValidationError,
)
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.work_graph import GraphItem, GraphLink, find_loop

ITEMS: Final = "work_items"
LINKS: Final = "work_links"
DATES: Final = "work_item_dates"
ITEM_PLACES: Final = "work_item_places"
PARTIES: Final = "parties"
PLACES: Final = "places"
PRIORITY_LISTS: Final = "priority_lists"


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


def tracker_is_open() -> bool:
    return get_settings().tracker.open


def require_open(ctx: WriteContext) -> None:
    """Refuse every tracker write but the import while the tracker is closed."""
    if ctx.actor.kind != "import" and not tracker_is_open():
        raise TrackerClosedError(
            "The work tracker is not open yet: it opens when the current tracker moves in"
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
    ) -> TrackerChange | None:
        """Record one field's change; nothing when the value is unchanged, unless forced."""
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
            for_person_id=actor.for_person_id,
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

        The id, the creation time, and the ref are left out: a new item's ref is
        recorded once, as ``W-<n>``, by its caller.
        """
        new_values = cast(dict[str, object], asdict(after, recurse=False))  # pyright: ignore[reportArgumentType]
        old_values = (
            cast(dict[str, object], asdict(before, recurse=False))  # pyright: ignore[reportArgumentType]
            if before is not None
            else {}
        )
        for name, new in new_values.items():
            if name not in {"id", "created_at", "ref"}:
                self.record(table, record_id, name, old_values.get(name), new)

    async def save(self, uow: UnitOfWorkProtocol) -> None:
        if self.changes:
            await uow.tracker_changes.add_batch(self.changes)


def field_value(record: object, name: str) -> object:
    return cast(object, getattr(record, name))


def built[**P, R](make: Callable[P, R], /, *args: P.args, **kwargs: P.kwargs) -> R:
    """Build a record; an unknown field or a broken rule becomes a ValidationError."""
    try:
        return make(*args, **kwargs)
    except (TypeError, ValueError) as e:
        raise ValidationError(str(e)) from e


def patched[T](record: T, patch: Mapping[str, object]) -> T:
    """``record`` with ``patch`` applied; a broken rule becomes a ValidationError."""
    return built(evolve, record, **patch)  # pyright: ignore[reportArgumentType]


async def require_item(uow: UnitOfWorkProtocol, item_id: UUID) -> WorkItem:
    return await require_by_id(uow.work_items.get_by_id, item_id, "Item")


async def require_item_for_update(uow: UnitOfWorkProtocol, item_id: UUID) -> WorkItem:
    """The item, its row locked until the transaction ends."""
    return await require_by_id(uow.work_items.get_for_update, item_id, "Item")


async def check_no_loop(
    uow: UnitOfWorkProtocol,
    *,
    moved: Sequence[WorkItem] = (),
    added: Sequence[tuple[UUID, UUID]] = (),
) -> None:
    """Under the graph lock, refuse a write that would close a loop (rule 1)."""
    await uow.work_items.lock_graph()
    items = await uow.work_items.list_all()
    graph = {i.id: GraphItem(i.id, i.parent_id) for i in [*items, *moved]}
    links = [
        GraphLink(link.item_id, link.blocker_id)
        for link in await uow.work_links.list_active()
    ]
    loop = find_loop(graph.values(), [*links, *starmap(GraphLink, added)])
    if loop:
        by_id = {i.id: i for i in items}
        names = [format_ref(by_id[i].ref) if i in by_id else str(i) for i in loop]
        raise LoopError(f"That would make a loop: {' -> '.join(names)}")


def new_date(
    item_id: UUID, kind: str, value: date | None, source: str, confirmed: date | None
) -> ItemDate:
    return ItemDate(
        id=uuid4(),
        item_id=item_id,
        kind=kind,  # pyright: ignore[reportArgumentType]
        value=value,
        source=source,
        confirmed_on=confirmed,
    )
