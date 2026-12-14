"""The daily notice per owner, and what a person sends back from it.

The app composes one notice per person a day, as of the start of that day in the
household's time zone, from the person's first view: what others changed on their work the day before, then what
needs them (the first view's Needs you), then counts of what waits on the Work page
(decisions to make now, named up to three, captures to file, changes to review), and any
service token near its expiry. A section shows three lines and counts the rest. An
agent run of many writes is one line, by the run's reason (``work_runs``). Lines
use the first view's words: month names, what an item waits on, and its flags. Each
notice also gives the person's phone list: the tasks on Needs you they can mark done, by
ref, and nothing else. An outside sender delivers both.

What comes back, each recorded as that person with channel ``notice`` and kept by its
event id so a retried send lands once with the same reply:

- a tick marks an item done;
- an untick reopens an item that is still done, to the status it had before that
  person's tick, and changes nothing otherwise (an Undo after Done on the Work page
  runs the same rule);
- a capture records a thought in plain words, which waits on that person's first view
  until it is filed (onto an item, or as a new one) or dismissed with a reason. Either
  person files or dismisses it; an agent files only the captures of the person it acts
  for (``check_capture_actor``).

A tick or untick on an item the person neither owns nor does is refused.
"""

from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta
import json
from operator import itemgetter
from typing import Final, Literal, cast
from uuid import UUID, uuid4

from attrs import define, evolve

from src.application.use_cases._shared.entity_lookup import require_by_id
from src.application.use_cases._shared.household_clock import day_start
from src.application.use_cases._shared.tracker_writes import (
    CAPTURES,
    ITEMS,
    Actor,
    ChangeRecorder,
    CreateItemCommand,
    WriteContext,
    apply_item_changes,
    built,
    check_item_parent,
    insert_item,
    require_item_for_update,
)
from src.application.use_cases.service_tokens import list_tokens
from src.application.use_cases.work.first_view import (
    NOTICE_LINES,
    FirstView,
    Line,
    count_of,
    dotted,
    first_view,
    needed_by,
    one_line,
    run_line,
)
from src.application.use_cases.work.items import capture_context
from src.application.use_cases.work.reads import TrackerRead, read_tracker
from src.domain.entities.work import (
    ItemStatus,
    ItemType,
    TrackerChange,
    WorkCapture,
    WorkItem,
    by_write,
    format_ref,
    owner_of,
    parse_ref,
    people_of,
)
from src.domain.exceptions import ForbiddenError, NotFoundError, ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.work_runs import agent_runs, folded_runs
from src.domain.work_status import day_text

TICKED: Final = "Ticked on the daily notice"
UNTICKED: Final = "Unticked on the daily notice"


# --- The notice -----------------------------------------------------------

# A status change by someone else, in words.
_STATUS_WORDS: Final[Mapping[str, str]] = {
    "open": "Set open",
    "on_hold": "Put on hold",
    "done": "Marked done",
    "dropped": "Dropped",
    "decided": "Decided",
    "final": "Confirmed",
    "merged": "Merged",
    "proposed": "Proposed",
}


@define(frozen=True, slots=True)
class NoticeSection:
    heading: str
    lines: tuple[str, ...]


@define(frozen=True, slots=True)
class Reminder:
    """One line of a person's phone list: a task on their Needs you that they can tick,
    by its ref."""

    ref: str
    text: str


@define(frozen=True, slots=True)
class Notice:
    person_id: UUID
    name: str
    sections: tuple[NoticeSection, ...]
    reminders: tuple[Reminder, ...]


def _shortened(lines: Sequence[str]) -> tuple[str, ...]:
    """The first lines, then how many more there are."""
    more = len(lines) - NOTICE_LINES
    return (*lines[:NOTICE_LINES], *((f"and {more} more",) if more > 0 else ()))


def _needs_you(line: Line) -> str:
    """A first-view line, shorter: its title on one line, project and date, what it
    waits on, and its flag (else "Late")."""
    return dotted(
        one_line(line.item.title),
        line.meta,
        line.waits,
        line.asked,
        line.flag or ("Late" if line.late else None),
    )


def _to_decide(view: FirstView) -> str:
    """How many decisions the person can make now, the first three by title."""
    titles = [one_line(x.item.title) for x in (*view.to_decide, *view.ours_to_decide)]
    more = len(titles) - NOTICE_LINES
    named = ", ".join(titles[:NOTICE_LINES]) + (
        f", and {more} more" if more > 0 else ""
    )
    return f"{len(titles)} to decide: {named}"


def _news(
    read: TrackerRead, view: FirstView, names: Mapping[UUID, str], reader: UUID
) -> list[str]:
    """The reader's items that the other person or an agent changed in the day before
    the read, the newest first, each with what changed and who changed it. An agent
    run that folds (``folded_runs``) is one line in place of its items' lines."""
    since = read.now - timedelta(days=1)
    on_view = {
        line.item.id
        for line in (*view.needs_you, *view.to_decide, *view.ours_to_decide)
    }
    found: dict[UUID, list[TrackerChange]] = {}
    for c in read.changes:
        if since <= c.at < read.now and _by_another(c, reader):
            found.setdefault(c.record_id, []).append(c)
    shown = {
        item: changes
        for item_id, changes in found.items()
        if (item := read.items.get(item_id)) is not None
        and (item_id in on_view or reader in needed_by(read, item))
    }
    runs = folded_runs(
        by_write(c for changes in shown.values() for c in changes),
        agent_runs(read.changes),
    )
    folded = {i for r in runs for i in r.change_ids}
    said = [(r.at, run_line(r)) for r in runs]
    for item, changes in shown.items():
        left = [c for c in changes if c.id not in folded]
        if left:
            said.append(_what_changed(item, left, names))
    return [text for _, text in sorted(said, key=itemgetter(0), reverse=True)]


def _by_another(change: TrackerChange, reader: UUID) -> bool:
    """Whether the other person or an agent made the change, and it applied."""
    return (
        change.state == "applied"
        and change.actor_kind in {"person", "agent"}
        and change.person_id != reader
    )


def _what_changed(
    item: WorkItem, changes: Sequence[TrackerChange], names: Mapping[UUID, str]
) -> tuple[datetime, str]:
    """When and what changed on one item, by its newest status change, else its newest
    change. A status set from nothing is the item's creation."""
    status = [c for c in changes if c.field == "status"]
    change = status[-1] if status else changes[-1]
    if not status:
        words = "Changed"
    elif change.old_value is None:
        words = "Proposed" if change.new_value == "proposed" else "Added"
    else:
        words = _STATUS_WORDS.get(change.new_value or "", "Changed")
    who = change.author(names.get(change.person_id) if change.person_id else None)
    return change.at, dotted(one_line(item.title), f"{words} by {who}")


async def _notice(
    uow: UnitOfWorkProtocol,
    read: TrackerRead,
    names: Mapping[UUID, str],
    person_id: UUID,
    tokens: Sequence[str],
) -> Notice:
    """One person's notice from their first view. Empty sections are left out."""
    view = await first_view(uow, person_id, read)
    on_page = (
        (len(view.to_decide) + len(view.ours_to_decide), _to_decide(view)),
        (
            len(view.captures),
            count_of(len(view.captures), "capture", "captures") + " to file",
        ),
        (view.agent_changes, view.agent_line or ""),
    )
    today = read.now.date()
    sections = (
        NoticeSection(
            f"New since {day_text(today - timedelta(days=1), today)}",
            _shortened(_news(read, view, names, person_id)),
        ),
        NoticeSection(
            "Needs you", _shortened([_needs_you(line) for line in view.needs_you])
        ),
        NoticeSection("On the Work page", tuple(text for n, text in on_page if n)),
        NoticeSection(
            "Tokens expiring",
            tuple(f"{t}: rotate it on the Settings page" for t in tokens),
        ),
    )
    reminders = tuple(
        Reminder(format_ref(line.item.ref), one_line(line.item.title))
        for line in view.needs_you
        if line.can_mark_done
    )
    return Notice(
        person_id, names[person_id], tuple(s for s in sections if s.lines), reminders
    )


async def compose_notices(uow: UnitOfWorkProtocol, day: date) -> list[Notice]:
    """One notice per person, as of the start of ``day`` in the household's time zone."""
    now = day_start(day)
    read = await read_tracker(uow, now)
    names = {p.id: p.name for p in await uow.persons.get_all()}
    warnings = [t.name for t in await list_tokens(uow) if t.expiring_soon(now)]
    return [
        await _notice(uow, read, names, person_id, warnings)
        for person_id in sorted(names, key=lambda p: names[p])
    ]


# --- What comes back ------------------------------------------------------

type TickKind = Literal["done", "undone"]


@define(frozen=True, slots=True)
class TickReply:
    ref: str
    status: str

    def to_json(self) -> str:
        return json.dumps({"ref": self.ref, "status": self.status})

    @classmethod
    def from_json(cls, text: str) -> TickReply:
        data = cast(dict[str, str], json.loads(text))
        return cls(ref=data["ref"], status=data["status"])


async def _replayed(uow: UnitOfWorkProtocol, event_id: str, kind: str) -> str | None:
    """The stored reply of an event sent again, or None for a new one. Raise
    ValidationError when the id names an event of another kind."""
    found = await uow.notice_events.reply_for(event_id)
    if found is None:
        return None
    stored_kind, reply = found
    if stored_kind != kind:
        raise ValidationError(f"Event {event_id} was a {stored_kind}, not a {kind}")
    return reply


def _ctx(person_id: UUID, why: str) -> WriteContext:
    """Changes are stamped when they arrive, so their order is the order they landed;
    the phone's own time is kept with the event (``notice_events``)."""
    return WriteContext(actor=Actor.person(person_id, channel="notice"), why=why)


async def tick(
    uow: UnitOfWorkProtocol,
    event_id: str,
    person_id: UUID,
    ref: str,
    kind: TickKind,
    at: datetime,
) -> TickReply:
    """Mark done (tick) or reverse that person's own tick (untick)."""
    stored = await _replayed(uow, event_id, kind)
    if stored is not None:
        return TickReply.from_json(stored)
    number = parse_ref(ref)
    item = await uow.work_items.get_by_ref(number) if number is not None else None
    if item is None:
        raise NotFoundError(f"No item {ref}")
    items = {i.id: i for i in await uow.work_items.list_all()}
    parties = await uow.parties.list_all()
    doer = next((p for p in parties if p.id == item.doer_party_id), None)
    people = people_of(doer, parties) if doer else []
    if person_id != owner_of(item, items) and person_id not in people:
        raise ForbiddenError("Only the item's owner or doer ticks it")
    item = await require_item_for_update(uow, item.id)
    reply = await (_tick if kind == "done" else _untick)(uow, person_id, item)
    await uow.notice_events.add(event_id, kind, person_id, ref, at, reply.to_json())
    await uow.commit()
    return reply


async def _tick(uow: UnitOfWorkProtocol, person_id: UUID, item: WorkItem) -> TickReply:
    recorder = ChangeRecorder.start(_ctx(person_id, TICKED))
    saved = await apply_item_changes(uow, recorder, item, {"status": "done"}, {})
    await recorder.save(uow)
    return TickReply(format_ref(saved.ref), saved.status)


async def _untick(
    uow: UnitOfWorkProtocol, person_id: UUID, item: WorkItem
) -> TickReply:
    saved, _ = await _undo_own_done(uow, _ctx(person_id, UNTICKED), item)
    return TickReply(format_ref(saved.ref), saved.status)


async def _undo_own_done(
    uow: UnitOfWorkProtocol, ctx: WriteContext, item: WorkItem
) -> tuple[WorkItem, bool]:
    """Reopen an item that is still done, to the status it had before the writer's own
    Done on the same channel (else before its newest Done); change nothing when it is
    not done. The writer's own Done, when found, is recorded as reversed. Return the
    item and whether it reopened."""
    if item.status != "done":
        return item, False
    dones = [
        c
        for c in await uow.tracker_changes.list_for_records([item.id])
        if c.field == "status" and c.new_value == "done" and c.state == "applied"
    ]
    own_done = next(
        (
            c
            for c in dones
            if c.channel == ctx.actor.channel and c.person_id == ctx.actor.person_id
        ),
        None,
    )
    before = own_done or next(iter(dones), None)
    recorder = ChangeRecorder.start(ctx)
    saved = await apply_item_changes(
        uow,
        recorder,
        item,
        {"status": (before.old_value if before else None) or "open"},
        {},
        {"status": own_done.id} if own_done else {},
    )
    await recorder.save(uow)
    if own_done is not None:
        await uow.tracker_changes.save(evolve(own_done, state="undone"))
    return saved, True


async def undo_done(
    uow: UnitOfWorkProtocol, ctx: WriteContext, item_id: UUID
) -> tuple[WorkItem, bool]:
    """Undo a person's own Done from the Work page, as an untick undoes a tick: the
    item, and whether it reopened."""
    item = await require_item_for_update(uow, item_id)
    undone = await _undo_own_done(uow, ctx, item)
    await uow.commit()
    return undone


async def capture(
    uow: UnitOfWorkProtocol, event_id: str, person_id: UUID, text: str, at: datetime
) -> WorkCapture:
    """Record a thought from the daily notice; a retried send returns the same capture."""
    stored = await _replayed(uow, event_id, "capture")
    if stored is not None:
        found = await uow.captures.get_by_id(
            UUID(cast(dict[str, str], json.loads(stored))["id"])
        )
        assert found is not None  # ruff: ignore[assert] (stored with its capture)
        return found
    new = built(
        WorkCapture,
        id=uuid4(),
        person_id=person_id,
        text=text.strip(),
        captured_at=at,
        event_id=event_id,
    )
    recorder = ChangeRecorder.start(_ctx(person_id, "Captured on the daily notice"))
    await uow.captures.save(new)
    recorder.record(CAPTURES, new.id, "text", None, new.text)
    await recorder.save(uow)
    await uow.notice_events.add(
        event_id, "capture", person_id, None, at, json.dumps({"id": str(new.id)})
    )
    await uow.commit()
    return new


@define(frozen=True, slots=True)
class NewItem:
    """A new item to file a capture as."""

    type: ItemType
    title: str
    parent_id: UUID | None = None

    def __attrs_post_init__(self) -> None:
        if not self.title.strip():
            raise ValidationError("A new item needs a title")


@define(frozen=True, slots=True)
class Filing:
    """Where a capture goes: an existing item, or a new item, and the status it has
    or lands at; ``ctx`` is the context of the write that files it."""

    capture: WorkCapture
    target: WorkItem | NewItem
    status: ItemStatus
    ctx: WriteContext


async def _open_capture(
    uow: UnitOfWorkProtocol, ctx: WriteContext, capture_id: UUID
) -> tuple[WorkCapture, WriteContext]:
    """The capture, when it is still open and the writer may act on it, with the
    context of the write on it (``capture_context``)."""
    found = await require_by_id(uow.captures.get_by_id, capture_id, "Capture")
    ctx = capture_context(ctx, found, await uow.persons.get_by_id(found.person_id))
    if not found.is_open:
        raise ValidationError("This capture was already filed or dismissed")
    return found, ctx


async def _check_filing(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    capture_id: UUID,
    onto: UUID | NewItem,
) -> Filing:
    """Check that a capture can be filed onto an existing item (``onto`` its id) or as
    a new item, and write nothing. A merged item takes no capture."""
    found, ctx = await _open_capture(uow, ctx, capture_id)
    if isinstance(onto, NewItem):
        await check_item_parent(uow, onto.type, onto.parent_id)
        return Filing(found, onto, "open", ctx)
    item = await require_item_for_update(uow, onto)
    if item.status == "merged":
        raise ValidationError(
            "That item was merged into another; file the capture onto that one"
        )
    return Filing(found, item, item.status, ctx)


async def file_capture(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    capture_id: UUID,
    onto: UUID | NewItem,
) -> WorkItem:
    """File a capture in one write, onto an existing item or as a new one.

    The capture is the source of every change the filing records: its words on the
    item (with its id as the value read), and the item on the capture. A new item lands
    open; a new project or decision belongs to the capture's person.
    """
    filing = await _check_filing(uow, ctx, capture_id, onto)
    found, ctx = filing.capture, filing.ctx
    recorder = ChangeRecorder.start(ctx)
    match filing.target:
        case NewItem() as new:
            owned = new.type in {"project", "decision"}
            item = await insert_item(
                uow,
                recorder,
                CreateItemCommand(
                    type=new.type,
                    title=new.title,
                    parent_id=new.parent_id,
                    ctx=ctx,
                    status=filing.status,
                    fields={"owner_person_id": found.person_id} if owned else {},
                ),
            )
        case WorkItem() as item:
            pass
    # The capture's id, as what the filing read, ties this change to the capture.
    recorder.record(
        ITEMS, item.id, "capture", None, found.text, value_read=str(found.id)
    )
    await uow.captures.save(evolve(found, filed_item_id=item.id))
    recorder.record(CAPTURES, found.id, "filed_as", None, format_ref(item.ref))
    await recorder.save(uow)
    await uow.commit()
    return item


async def dismiss_capture(
    uow: UnitOfWorkProtocol, ctx: WriteContext, capture_id: UUID, reason: str
) -> WorkCapture:
    """Dismiss a capture with a reason."""
    if not reason.strip():
        raise ValidationError("Say why it is dismissed")
    found, ctx = await _open_capture(uow, ctx, capture_id)
    recorder = ChangeRecorder.start(ctx)
    saved = await uow.captures.save(evolve(found, dismissed_reason=reason.strip()))
    recorder.record(CAPTURES, found.id, "dismissed", None, reason.strip())
    await recorder.save(uow)
    await uow.commit()
    return saved
