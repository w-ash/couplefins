"""The daily notice per owner, and what a person sends back from it.

The app composes one notice per person a day: firm dues first, then what only a person
can do (decisions to make, work to mark done, Proposed items to say yes or no to,
captures to file, held changes to settle), then what waits on others, and any service
token near its expiry. It lists the same items as that person's first view. An outside
sender delivers it.

What comes back, each recorded as that person with channel ``notice`` and kept by its
event id so a retried send lands once with the same reply:

- a tick marks an item done;
- an untick reverses that person's own tick when nothing changed the item since, and
  otherwise is held for that person with both values shown;
- a capture records a thought in plain words, which waits on that person's first view
  until it is filed as an item or dismissed with a reason.

A tick or untick on an item the person neither owns nor does is refused.
"""

from collections.abc import Sequence
from datetime import UTC, date, datetime
import json
from typing import Final, Literal, cast
from uuid import UUID, uuid4

from attrs import define, evolve

from src.application.use_cases._shared.entity_lookup import require_by_id
from src.application.use_cases._shared.tracker_writes import (
    ITEMS,
    Actor,
    ChangeRecorder,
    WriteContext,
    apply_item_changes,
    require_item_for_update,
    require_open,
)
from src.application.use_cases.service_tokens import list_tokens
from src.application.use_cases.work.first_view import (
    FirstView,
    Line,
    Section,
    first_view,
)
from src.application.use_cases.work.items import CreateItemCommand, create_item
from src.application.use_cases.work.reads import read_tracker
from src.domain.entities.work import (
    ItemType,
    WorkCapture,
    WorkItem,
    format_ref,
    owner_of,
    parse_ref,
)
from src.domain.exceptions import ForbiddenError, NotFoundError, ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol

CAPTURES: Final = "work_captures"
TICKED: Final = "Ticked on the daily notice"
UNTICKED: Final = "Unticked on the daily notice"


# --- The notice -----------------------------------------------------------


@define(frozen=True, slots=True)
class NoticeSection:
    heading: str
    lines: tuple[str, ...]


@define(frozen=True, slots=True)
class Notice:
    person_id: UUID
    name: str
    sections: tuple[NoticeSection, ...]


def _line(line: Line) -> str:
    parts = [line.item.title]
    if line.when is not None:
        parts.append(line.when.isoformat())
    if line.detail:
        parts.append(line.detail)
    if line.stale:
        parts.append("no recent news")
    return " · ".join(parts)


def _lines(section: Section) -> tuple[str, ...]:
    """A first-view section's lines, then how many more it holds."""
    more = (f"and {section.more} more",) if section.more else ()
    return (*(_line(x) for x in section.lines), *more)


def compose_notice(
    person_id: UUID,
    name: str,
    view: FirstView,
    proposed: Sequence[WorkItem],
    captures: Sequence[WorkCapture],
    tokens: Sequence[str],
) -> Notice:
    """One person's notice from their first view. Empty sections are left out."""
    sections = [
        NoticeSection("Firm dues", _lines(view.firm_dues)),
        NoticeSection("To decide", _lines(view.decisions_due)),
        NoticeSection("Yours to do or mark done", _lines(view.mine)),
        NoticeSection("Proposed: yes or no", tuple(p.title for p in proposed)),
        NoticeSection("Captured, to file", tuple(c.text for c in captures)),
        NoticeSection(
            "Held for you",
            (f"{view.held} agent change(s) to apply or refuse",) if view.held else (),
        ),
        NoticeSection("Waiting on others", _lines(view.waiting)),
        NoticeSection(
            "Tokens expiring",
            tuple(f"{t}: rotate it on the Settings page" for t in tokens),
        ),
    ]
    return Notice(person_id, name, tuple(s for s in sections if s.lines))


async def compose_notices(uow: UnitOfWorkProtocol, day: date) -> list[Notice]:
    """One notice per person, for ``day``."""
    persons = await uow.persons.get_all()
    captures = await uow.captures.list_all()
    read = await read_tracker(uow)
    items = dict(read.items)
    now = datetime.combine(day, datetime.min.time(), tzinfo=UTC)
    warnings = [t.name for t in await list_tokens(uow) if t.expiring_soon(now)]
    notices: list[Notice] = []
    for person in sorted(persons, key=lambda p: p.name):
        view = await first_view(uow, person.id)
        proposed = [
            i
            for i in items.values()
            if i.status == "proposed" and owner_of(i, items) in {person.id, None}
        ]
        mine = [c for c in captures if c.person_id == person.id and c.is_open]
        notices.append(
            compose_notice(person.id, person.name, view, proposed, mine, warnings)
        )
    return notices


# --- What comes back ------------------------------------------------------

type TickKind = Literal["done", "undone"]


@define(frozen=True, slots=True)
class TickReply:
    ref: str
    status: str
    state: Literal["applied", "held"]

    def to_json(self) -> str:
        return json.dumps({"ref": self.ref, "status": self.status, "state": self.state})

    @classmethod
    def from_json(cls, text: str) -> TickReply:
        data = cast(dict[str, str], json.loads(text))
        state: Literal["applied", "held"] = (
            "held" if data["state"] == "held" else "applied"
        )
        return cls(ref=data["ref"], status=data["status"], state=state)


def _ctx(person_id: UUID, why: str) -> WriteContext:
    """Changes are stamped when they arrive, so their order is the order they landed;
    the phone's own time is kept with the event (``notice_events``)."""
    return WriteContext(actor=Actor.person(person_id, channel="notice"), why=why)


async def _doer_people(uow: UnitOfWorkProtocol, party_id: UUID | None) -> set[UUID]:
    if party_id is None:
        return set()
    parties = {p.id: p for p in await uow.parties.list_all()}
    party = parties.get(party_id)
    if party is None:
        return set()
    if party.person_id is not None:
        return {party.person_id}
    return {
        p.person_id
        for p in parties.values()
        if p.member_of_id == party.id and p.person_id
    }


async def tick(
    uow: UnitOfWorkProtocol,
    event_id: str,
    person_id: UUID,
    ref: str,
    kind: TickKind,
    at: datetime,
) -> TickReply:
    """Mark done (tick) or reverse that person's own tick (untick)."""
    stored = await uow.notice_events.reply_for(event_id)
    if stored is not None:
        return TickReply.from_json(stored)
    number = parse_ref(ref)
    item = await uow.work_items.get_by_ref(number) if number is not None else None
    if item is None:
        raise NotFoundError(f"No item {ref}")
    items = {i.id: i for i in await uow.work_items.list_all()}
    people = await _doer_people(uow, item.doer_party_id)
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
    return TickReply(format_ref(saved.ref), saved.status, "applied")


async def _untick(
    uow: UnitOfWorkProtocol, person_id: UUID, item: WorkItem
) -> TickReply:
    history = await uow.tracker_changes.list_for_records([item.id])
    last = history[0] if history else None
    own_tick = next(
        (
            c
            for c in history
            if c.field == "status"
            and c.new_value == "done"
            and c.channel == "notice"
            and c.person_id == person_id
            and c.state == "applied"
        ),
        None,
    )
    recorder = ChangeRecorder.start(_ctx(person_id, UNTICKED))
    if (
        own_tick is not None
        and last is not None
        and last.id == own_tick.id
        and item.status == "done"
    ):
        restore = own_tick.old_value or "open"
        saved = await apply_item_changes(
            uow, recorder, item, {"status": restore}, {}, reverses=own_tick.id
        )
        await recorder.save(uow)
        await uow.tracker_changes.save(evolve(own_tick, state="undone"))
        return TickReply(format_ref(saved.ref), saved.status, "applied")
    recorder.record(
        ITEMS,
        item.id,
        "status",
        item.status,
        own_tick.old_value if own_tick else "open",
        value_read="done",
        state="held",
    )
    held = recorder.changes[-1]
    recorder.changes[-1] = evolve(held, for_person_id=person_id)
    await recorder.save(uow)
    return TickReply(format_ref(item.ref), item.status, "held")


async def capture(
    uow: UnitOfWorkProtocol, event_id: str, person_id: UUID, text: str, at: datetime
) -> WorkCapture:
    """Record a thought from the daily notice; a retried send returns the same capture."""
    stored = await uow.notice_events.reply_for(event_id)
    if stored is not None:
        found = await uow.captures.get_by_id(
            UUID(cast(dict[str, str], json.loads(stored))["id"])
        )
        assert found is not None  # ruff: ignore[assert] (stored with its capture)
        return found
    try:
        new = WorkCapture(
            id=uuid4(),
            person_id=person_id,
            text=text.strip(),
            captured_at=at,
            event_id=event_id,
        )
    except ValueError as e:
        raise ValidationError(str(e)) from e
    recorder = ChangeRecorder.start(_ctx(person_id, "Captured on the daily notice"))
    await uow.captures.save(new)
    recorder.record(CAPTURES, new.id, "text", None, new.text)
    await recorder.save(uow)
    await uow.notice_events.add(
        event_id, "capture", person_id, None, at, json.dumps({"id": str(new.id)})
    )
    await uow.commit()
    return new


async def _open_capture(uow: UnitOfWorkProtocol, capture_id: UUID) -> WorkCapture:
    found = await require_by_id(uow.captures.get_by_id, capture_id, "Capture")
    if not found.is_open:
        raise ValidationError("This capture was already filed or dismissed")
    return found


async def file_capture(
    uow: UnitOfWorkProtocol,
    ctx: WriteContext,
    capture_id: UUID,
    item_type: ItemType,
    title: str,
    parent_id: UUID | None,
) -> WorkItem:
    """File a capture as a new item: open when a person files it, Proposed when an
    agent proposes where it goes."""
    require_open(ctx)
    filed = await _open_capture(uow, capture_id)
    status = "open" if ctx.actor.kind == "person" else "proposed"
    if item_type in {"project", "decision"} and status == "open":
        fields: dict[str, object] = {"owner_person_id": filed.person_id}
    else:
        fields = {}
    item = await create_item(
        uow,
        CreateItemCommand(
            type=item_type,
            title=title,
            parent_id=parent_id,
            ctx=ctx,
            status=status,
            fields=fields,
        ),
    )
    recorder = ChangeRecorder.start(ctx)
    await uow.captures.save(evolve(filed, filed_item_id=item.id))
    recorder.record(CAPTURES, filed.id, "filed_as", None, format_ref(item.ref))
    await recorder.save(uow)
    await uow.commit()
    return item


async def dismiss_capture(
    uow: UnitOfWorkProtocol, ctx: WriteContext, capture_id: UUID, reason: str
) -> WorkCapture:
    """Dismiss a capture with a reason."""
    if not reason.strip():
        raise ValidationError("Say why it is dismissed")
    recorder = ChangeRecorder.start(ctx)
    found = await _open_capture(uow, capture_id)
    saved = await uow.captures.save(evolve(found, dismissed_reason=reason.strip()))
    recorder.record(CAPTURES, found.id, "dismissed", None, reason.strip())
    await recorder.save(uow)
    await uow.commit()
    return saved
