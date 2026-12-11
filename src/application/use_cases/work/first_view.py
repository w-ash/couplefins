"""The first view: what one person opens most, on one phone screen.

In order: the reader's newest priority list (else the newest by anyone) with each step's
projects; decisions due, with decide-by and what each changes; what the reader owns that
is ready or late; what waits on someone; and firm dues, with who set them and what a miss
costs. Each line carries the source and date of its status, and says when it is stale.
Sections are short (``SECTION_LIMIT`` lines) and say how many more there are. A caller
that shows its own fold passes ``section_limit=None`` to get every line.
"""

from collections.abc import Sequence
from datetime import date, datetime
from typing import Final
from uuid import UUID

from attrs import define

from src.application.use_cases.work.held import agent_changes_for, held_for
from src.application.use_cases.work.reads import TrackerRead, read_tracker
from src.domain.entities.work import (
    OPEN_STATUSES,
    PriorityList,
    TrackerChange,
    WorkCapture,
    WorkItem,
    ancestors,
    owner_of,
)
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol

SECTION_LIMIT: Final = 5
_STALE_FLAGS: Final = frozenset({"no_news", "not_confirmed", "waiting_overdue"})


@define(frozen=True, slots=True)
class Line:
    """One item on the first view. ``status_by`` is a person's name, an agent's token
    name, or "import"; ``stale`` is True when a flag says the status may be out of date."""

    item: WorkItem
    state: str
    project: WorkItem | None
    status_by: str | None
    status_source: str | None
    status_at: datetime | None
    stale: bool
    flags: tuple[str, ...]
    when: date | None = None
    detail: str | None = None


@define(frozen=True, slots=True)
class Section:
    lines: tuple[Line, ...]
    more: int


@define(frozen=True, slots=True)
class StepView:
    position: int
    text: str
    projects: tuple[Line, ...]


@define(frozen=True, slots=True)
class FirstView:
    as_of: datetime
    priority_list: PriorityList | None
    steps: tuple[StepView, ...]
    decisions_due: Section
    mine: Section
    waiting: Section
    firm_dues: Section
    held: int
    agent_changes: int
    # The reader's captures from the daily notice, waiting to be filed.
    captures: tuple[WorkCapture, ...] = ()


def _section(lines: Sequence[Line], limit: int | None) -> Section:
    if limit is None:
        return Section(lines=tuple(lines), more=0)
    return Section(lines=tuple(lines[:limit]), more=max(len(lines) - limit, 0))


class _Lines:
    def __init__(self, read: TrackerRead, names: dict[UUID, str]) -> None:
        self.read = read
        self.names = names
        self.last_status: dict[UUID, TrackerChange] = {}
        # Only an applied change sets the current value. A held change waits; a settled
        # one applied, if at all, as the settler's own change; an undone one has a
        # newer change that reverses it.
        for c in sorted(read.changes, key=lambda c: c.at):
            if c.field in {"status", "ref"} and c.state == "applied":
                self.last_status[c.record_id] = c

    def project_of(self, item: WorkItem) -> WorkItem | None:
        chain = [item, *ancestors(item, self.read.items)]
        return next((n for n in chain if n.type == "project"), None)

    def line(
        self, item: WorkItem, when: date | None = None, detail: str | None = None
    ) -> Line:
        view = self.read.views[item.id]
        change = self.last_status.get(item.id)
        by: str | None = None
        if change is not None:
            if change.actor_kind == "import":
                by = "imported"
            else:
                by = change.author(
                    self.names.get(change.person_id) if change.person_id else None
                )
        return Line(
            item=item,
            state=view.state,
            project=self.project_of(item),
            status_by=by,
            status_source=change.source if change else None,
            status_at=change.at if change else None,
            stale=bool(_STALE_FLAGS & set(view.flags)),
            flags=view.flags,
            when=when,
            detail=detail,
        )


def _follows(count: int) -> str | None:
    if count == 0:
        return None
    return "1 item follows from it" if count == 1 else f"{count} items follow from it"


def _party_name(read: TrackerRead, party_id: UUID | None) -> str | None:
    party = read.parties.get(party_id) if party_id else None
    return party.name if party else None


async def open_captures(uow: UnitOfWorkProtocol, person_id: UUID) -> list[WorkCapture]:
    """One person's captures from the daily notice that wait to be filed or dismissed."""
    return [
        c
        for c in await uow.captures.list_all()
        if c.person_id == person_id and c.is_open
    ]


async def first_view(
    uow: UnitOfWorkProtocol,
    person_id: UUID,
    section_limit: int | None = SECTION_LIMIT,
    read: TrackerRead | None = None,
) -> FirstView:
    """The first view for one person. ``section_limit=None`` keeps every line; ``read``
    is a tracker read the caller already holds."""
    read = read or await read_tracker(uow)
    names = {p.id: p.name for p in await uow.persons.get_all()}
    captures = await open_captures(uow, person_id)
    held = await held_for(uow, person_id)
    agent = await agent_changes_for(uow, person_id)
    lines = _Lines(read, names)
    items = [i for i in read.items.values() if i.status in OPEN_STATUSES]
    lists = sorted(read.priority_lists, key=lambda lst: lst.written_at, reverse=True)
    newest = next(
        (lst for lst in lists if lst.writer_person_id == person_id), None
    ) or (lists[0] if lists else None)
    steps = tuple(
        StepView(
            position=s.position,
            text=s.text,
            projects=tuple(
                lines.line(read.items[i]) for i in s.item_ids if i in read.items
            ),
        )
        for s in (newest.steps if newest else ())
    )
    decisions = sorted(
        (
            lines.line(
                d,
                when=read.views[d.id].decide_by,
                detail=_follows(len(read.tracker.descendants(d.id))),
            )
            for d in items
            if d.type == "decision" and d.status != "decided"
        ),
        key=lambda ln: (ln.when is None, ln.when or date.max, ln.item.title),
    )
    mine = sorted(
        (
            lines.line(i, when=i.firm_due or read.tracker.date_of(i.id, "finish"))
            for i in items
            if i.type == "task"
            and owner_of(i, read.items) == person_id
            and read.views[i.id].state in {"ready", "late", "underway"}
        ),
        key=lambda ln: (
            ln.state != "late",
            ln.when is None,
            ln.when or date.max,
            ln.item.title,
        ),
    )
    waiting = sorted(
        (
            lines.line(
                i,
                when=i.expect_by,
                detail=_party_name(read, i.waiting_on_party_id),
            )
            for i in items
            if i.waiting_on_party_id is not None
        ),
        key=lambda ln: (not ln.stale, ln.item.asked_on or date.max, ln.item.title),
    )
    firm = sorted(
        (
            lines.line(
                i,
                when=i.firm_due,
                detail=" · ".join(
                    x
                    for x in (
                        _party_name(read, i.firm_due_set_by_party_id),
                        i.miss_cost,
                    )
                    if x
                ),
            )
            for i in items
            if i.firm_due is not None
        ),
        key=lambda ln: (ln.when or date.max, ln.item.title),
    )
    return FirstView(
        as_of=read.now,
        priority_list=newest,
        steps=steps,
        decisions_due=_section(decisions, section_limit),
        mine=_section(mine, section_limit),
        waiting=_section(waiting, section_limit),
        firm_dues=_section(firm, section_limit),
        held=len(held),
        agent_changes=len(agent),
        captures=tuple(captures),
    )
