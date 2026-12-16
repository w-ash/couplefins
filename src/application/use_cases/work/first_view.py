"""The first view: what needs one person, then where each project stands.

The rule, in order; the page shows it as served:

1. Needs you. The tasks that need the reader now (``needs``: a date of theirs passed
   or is near, or an ask is due to be chased), late first, then flagged, then by date;
   then Proposed items for the reader to say yes or no to (theirs, or with no owner).
   Other ready or underway work needs no one and shows under its project. The page
   shows five lines and a count of the rest. The reader marks their open task done from
   its line. The Home count and the daily notice read this section.
2. To decide. Open decisions the reader can make now, those that most tasks wait on
   first: the ones the reader decides alone, and decided ones that wait on the reader's
   confirmation ("Your move"). Shared open decisions (either or both decide) are one
   "Ours to decide" line that opens to the list; blocked decisions are a count.
3. Projects. Every open project with its status, its forecast, and a bar of its tasks
   done. The reader's newest priority list (else the newest by anyone) orders them, step
   by step; the rest follow, underway first, then by forecast.
   A project with no done task shows no bar: closed work may not have been imported.
4. Waiting on others, and firm dues, for both people.
5. Finished and agreed: the Done projects, each with when it was closed (when a person
   or an agent closed it) and what it holds.

An item shows in one section only, the first of these that takes it. A section with
nothing recorded is named in one closing line, "None recorded". A line says what it
waits on ("After: <item>", "Waits on <party>, asked <date>"), a flag names the date that
passed and the next step, and statuses from the import are one page line, not a stamp on
every line.

A project page (``project_page``) uses the same lines: the project's own line and its
work as Next, Waiting, and settled.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import date, datetime, timedelta
from operator import itemgetter
from typing import Final
from uuid import UUID

from attrs import define, evolve

from src.application.use_cases.work.history import day_of, dotted, given_reason
from src.application.use_cases.work.reads import TrackerRead, read_tracker
from src.application.use_cases.work.undo import agent_changes_for, handling
from src.domain.entities.work import (
    BOTH,
    NOT_RECORDED,
    UNFINISHED_STATUSES,
    DateKind,
    PriorityList,
    TrackerChange,
    WorkCapture,
    WorkItem,
    ancestors,
    owner_of,
    people_of,
)
from src.domain.exceptions import NotFoundError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.work_runs import AgentRun, RunKey, agent_runs, folded_runs
from src.domain.work_status import (
    day_text,
    tasks_waiting_on,
    unresolved_blockers,
)

# Lines a notice section shows, and folded agent runs a line names, before it counts
# the rest.
NOTICE_LINES: Final = 3
# The longest title a notice line shows whole; a longer one is cut at a word.
ONE_LINE: Final = 60
# How far ahead a task's date needs its people now.
NEEDS_YOU_WITHIN: Final = timedelta(days=14)
_SETTLED: Final = frozenset({"decided", "final"})
# How long one person's filing or dismissal of the other's capture shows, with Undo.
HANDLED_WITHIN: Final = timedelta(days=7)
_BADGES: Final = {
    "late": "Late",
    "underway": "Underway",
    "on_hold": "On hold",
    "proposed": "Proposed",
}
_PROJECT_STATES: Final = {
    "not_started": "Not started",
    "underway": "Underway",
    "on_hold": "On hold",
}
# Late shows as the project's badge, so not in its words too.
_HEALTH: Final = {"on_track": "On track", "at_risk": "At risk"}


@define(frozen=True, slots=True)
class Line:
    """One item on the first view, in words.

    ``meta`` is its project and dates; ``badge`` a state its section does not already
    say; ``waits`` the item it comes after, ``after`` (and ``after_project`` its
    project), or whose confirmation it waits on; ``asked`` its ask ("Waits on <party>,
    asked <date>") unless its flag says it; ``flag`` its flags in words;
    ``status_note`` who set its status, when that was not the reader or the import;
    ``can_mark_done`` whether the reader marks it done here; ``can_answer`` whether it
    is a proposal to say yes or no to.
    """

    item: WorkItem
    project: WorkItem | None
    meta: str
    late: bool = False
    badge: str | None = None
    waits: str | None = None
    after: WorkItem | None = None
    after_project: WorkItem | None = None
    asked: str | None = None
    flag: str | None = None
    status_note: str | None = None
    can_mark_done: bool = False
    can_answer: bool = False


@define(frozen=True, slots=True)
class ProjectLine:
    """An open project: its status and forecast in words, and its tasks done of all.
    ``progress`` words the tasks done, and is None until a task is done."""

    project: WorkItem
    meta: str
    late: bool
    done: int
    total: int
    progress: str | None
    flag: str | None


@define(frozen=True, slots=True)
class FinishedLine:
    """A Done project: when it was closed, if known, and what it holds, in words."""

    project: WorkItem
    meta: str


@define(frozen=True, slots=True)
class ProjectGroup:
    """One step of the priority list with its projects, then the other projects under
    "Other projects" (no heading when there is no list)."""

    heading: str | None
    projects: tuple[ProjectLine, ...]


@define(frozen=True, slots=True)
class OthersCaptures:
    """The other person's open captures behind one line ("3 of Bob's to file");
    ``whose`` marks each of them ("Bob's")."""

    line: str
    whose: str
    captures: tuple[WorkCapture, ...]


@define(frozen=True, slots=True)
class HandledCapture:
    """A capture one person filed or dismissed for the other within
    ``HANDLED_WITHIN``: the change that did it, which either of them undoes, and what
    was done in words."""

    capture: WorkCapture
    change: TrackerChange
    words: str


@define(frozen=True, slots=True)
class FirstView:
    as_of: datetime
    needs_you: tuple[Line, ...]
    to_decide: tuple[Line, ...]
    ours_to_decide: tuple[Line, ...]
    # The decisions left out because they wait on other items, in words.
    blocked_decisions: str | None
    priority_list: PriorityList | None
    # Which list orders the projects, in words.
    priority_note: str
    projects: tuple[ProjectGroup, ...]
    waiting: tuple[Line, ...]
    firm_dues: tuple[Line, ...]
    finished: tuple[FinishedLine, ...]
    none_recorded: str | None
    imported: str | None
    agent_changes: int
    # The agent changes to review in words (``agent_line``); None when there are none.
    agent_line: str | None
    # The Captured section: the reader's open captures, the other person's, and the
    # captures one of them filed or dismissed for the other.
    captures: tuple[WorkCapture, ...]
    others_captures: OthersCaptures | None
    handled_captures: tuple[HandledCapture, ...]


def count_of(n: int, one: str, many: str) -> str:
    """The count with its words, "1 task" or "2 tasks"."""
    return f"{n} {one if n == 1 else many}"


def one_line(title: str) -> str:
    """The title, cut at a word to fit one line on a phone."""
    if len(title) <= ONE_LINE:
        return title
    return title[:ONE_LINE].rsplit(" ", 1)[0].rstrip(" ,;:.") + "…"


def run_line(run: AgentRun) -> str:
    """A folded agent run in words: its reason, and how many changes by which token;
    without one reason, the token and how many changes it made."""
    who = run.key.token_name or "An agent"
    changes = count_of(len(run.writes), "change", "changes")
    if run.why:
        return dotted(one_line(run.why), f"{changes} by {who}")
    return f"{who} made {changes}"


def agent_line(
    writes: Sequence[Sequence[TrackerChange]], runs: dict[UUID, RunKey]
) -> str | None:
    """The reader's agent changes to review, in one line: how many, or, when a run
    folds, the newest folded runs by their lines and a count of the rest, in which a
    run counts as one. None when there are none."""
    if not writes:
        return None
    folded = folded_runs(writes, runs)
    if not folded:
        return count_of(len(writes), "agent change", "agent changes") + " on your items"
    rest = len(writes) - sum(len(r.writes) for r in folded)
    rest += max(len(folded) - NOTICE_LINES, 0)
    named = "; ".join(run_line(r) for r in folded[:NOTICE_LINES])
    return f"Agent changes on your items: {named}" + (
        f"; and {rest} more" if rest else ""
    )


def needed_by(read: TrackerRead, item: WorkItem) -> list[UUID]:
    """The people an item needs when it needs anyone: its owner (its own, else the
    nearest up its parents), who answers for it, and the people its doer stands for.
    Each of them marks it done."""
    owner = owner_of(item, read.items)
    doer = read.parties.get(item.doer_party_id) if item.doer_party_id else None
    doers = people_of(doer, read.parties.values()) if doer else []
    return [*([owner] if owner else []), *(p for p in doers if p != owner)]


def asker(read: TrackerRead, item: WorkItem) -> UUID | None:
    """The person who asked for what the item waits on, when the record says: the
    author of the newest applied change to its ask, or the person an agent asked for."""
    found = [
        c
        for c in read.changes
        if c.record_id == item.id
        and c.field in {"waiting_on_party_id", "asked_on"}
        and c.state == "applied"
    ]
    if not found:
        return None
    last = found[-1]
    return last.person_id if last.actor_kind == "person" else last.for_person_id


def _date_needs(read: TrackerRead, item: WorkItem) -> bool:
    """Whether a date of the task needs its people: one passed (it is late, or a
    planned date passed unconfirmed), its start (until started) or finish is within 14
    days, or its firm due is within 14 days or its lead time."""
    view = read.views[item.id]
    if view.state == "late" or "not_confirmed" in view.flags:
        return True
    tracker, today = read.tracker, read.now.date()
    start = (
        None
        if tracker.date_of(item.id, "started")
        else tracker.date_of(item.id, "start")
    )
    if any(
        d is not None and d <= today + NEEDS_YOU_WITHIN
        for d in (start, tracker.date_of(item.id, "finish"))
    ):
        return True
    lead = max(NEEDS_YOU_WITHIN, timedelta(days=item.lead_time_days or 0))
    return item.firm_due is not None and item.firm_due <= today + lead


def needs(read: TrackerRead, item: WorkItem) -> frozenset[UUID]:
    """The people a task needs now: the one rule for Needs you, the Home count, the
    daily notice, and its phone list.

    A live task (open or on hold, not behind a pending choice) needs the people it
    needs (``needed_by``) when a date of it needs them (``_date_needs``), and needs whoever
    asked (else its owner) when its ask is due to be chased: past its expect-by, or two
    weeks after it was asked with no expect-by. Other work needs no one.
    """
    view = read.views[item.id]
    if (
        item.type != "task"
        or item.status not in UNFINISHED_STATUSES
        or view.state == "inactive"
    ):
        return frozenset()
    people: set[UUID] = set()
    if _date_needs(read, item):
        people.update(needed_by(read, item))
    if "waiting_overdue" in view.flags:
        chaser = asker(read, item) or owner_of(item, read.items)
        people.update({chaser} if chaser else set())
    return frozenset(people)


def proposals_for(read: TrackerRead, person_id: UUID) -> list[WorkItem]:
    """Proposed items for a person to say yes or no to: theirs, or with no owner."""
    return [
        i
        for i in read.items.values()
        if i.status == "proposed" and owner_of(i, read.items) in {person_id, None}
    ]


def firm_dues(read: TrackerRead) -> list[WorkItem]:
    """Open items with a firm due, soonest first."""
    return sorted(
        (
            i
            for i in read.items.values()
            if i.status in UNFINISHED_STATUSES and i.firm_due
        ),
        key=lambda i: (i.firm_due or date.max, i.title),
    )


def waiting_on_others(read: TrackerRead) -> list[WorkItem]:
    """Open items waiting on a party: flagged ones first, then the longest asked."""
    return sorted(
        (
            i
            for i in read.items.values()
            if i.status in UNFINISHED_STATUSES and i.waiting_on_party_id is not None
        ),
        key=lambda i: (not read.views[i.id].flags, i.asked_on or date.max, i.title),
    )


def party_name(read: TrackerRead, party_id: UUID | None) -> str | None:
    party = read.parties.get(party_id) if party_id else None
    return party.name if party else None


@define(frozen=True, slots=True)
class Settlement:
    """Who settled a decided or final decision since it was last open, and when the
    newest of them did. No one when no person's change settled it, as on import."""

    settled_by: tuple[UUID, ...]
    at: datetime | None


def settlements(changes: Sequence[TrackerChange]) -> dict[UUID, Settlement]:
    """Each record's settlement, from the change log (oldest first): the people whose
    applied status changes to Decided or Final are its newest status changes; an
    agent's names the person it acts for."""
    people: dict[UUID, list[UUID]] = {}
    at: dict[UUID, datetime] = {}
    ended: set[UUID] = set()
    for c in reversed(changes):
        if c.field != "status" or c.state != "applied" or c.record_id in ended:
            continue
        if c.new_value not in _SETTLED:
            ended.add(c.record_id)
            continue
        found = people.setdefault(c.record_id, [])
        who = (
            c.person_id
            if c.actor_kind == "person"
            else c.for_person_id
            if c.actor_kind == "agent"
            else None
        )
        if who is not None:
            at.setdefault(c.record_id, c.at)
            found.extend([] if who in found else [who])
    return {r: Settlement(tuple(p), at.get(r)) for r, p in people.items()}


def decider(read: TrackerRead, decision: WorkItem, settled: Settlement | None) -> str:
    """Who decides a decision not yet settled, by its rule ("Either of us decides",
    "Bob decides", "Both of us decide"). Who decided a settled one: the people who
    settled it, else its recorded decider ("Decided by Alice · Dec 3", "Decided by both
    of us"); "Decider not recorded" when neither names anyone. The date is the newest
    settling by a person, never the import's."""
    names, rule = read.names, decision.decided_by
    if decision.status not in _SETTLED:
        if rule == BOTH:
            return "Both of us decide"
        if rule is None or rule == NOT_RECORDED:
            return "Either of us decides"
        return f"{names.get(UUID(rule), 'One of us')} decides"
    people = settled.settled_by if settled else ()
    if len(people) > 1 or (not people and rule == BOTH):
        who = "both of us"
    elif people:
        who = names.get(people[0], "one of us")
    elif rule is not None and rule != NOT_RECORDED:
        who = names.get(UUID(rule), "one of us")
    else:
        return "Decider not recorded"
    when = settled.at if settled else None
    return dotted(
        f"Decided by {who}",
        day_text(when.astimezone(read.now.tzinfo).date(), read.now.date())
        if when
        else None,
    )


def _open_of(
    captures: Iterable[WorkCapture], person_id: UUID
) -> tuple[WorkCapture, ...]:
    return tuple(c for c in captures if c.person_id == person_id and c.is_open)


async def open_captures(
    uow: UnitOfWorkProtocol, person_id: UUID
) -> tuple[WorkCapture, ...]:
    """One person's captures from the daily notice that wait to be filed or dismissed."""
    return _open_of(await uow.captures.list_all(), person_id)


def _others_captures(
    words: Words, captures: Sequence[WorkCapture]
) -> OthersCaptures | None:
    """The other person's open captures, behind one line."""
    other = next((p for p in words.names if p != words.reader), None)
    others = _open_of(captures, other) if other else ()
    if not others:
        return None
    whose = f"{words.name(other)}'s"
    return OthersCaptures(f"{len(others)} of {whose} to file", whose, others)


def _handled_captures(
    words: Words, captures: Iterable[WorkCapture]
) -> tuple[HandledCapture, ...]:
    """The captures one person filed or dismissed for the other, where the reader is
    one of the two, newest first."""
    read = words.read
    newest_first: dict[UUID, list[TrackerChange]] = {}
    for c in reversed(read.changes):
        newest_first.setdefault(c.record_id, []).append(c)
    found: list[HandledCapture] = []
    for capture in captures:
        done = None if capture.is_open else handling(newest_first.get(capture.id, ()))
        if (
            done is None
            or done.at < read.now - HANDLED_WITHIN
            or done.actor_kind != "person"
            or words.reader not in {capture.person_id, done.person_id}
            or done.person_id == capture.person_id
        ):
            continue
        item = read.items.get(capture.filed_item_id) if capture.filed_item_id else None
        what = (
            f"filed it onto {item.title}"
            if item
            else f"dismissed it: {capture.dismissed_reason}"
        )
        said = (
            dotted(f"{words.name(capture.person_id)}'s", f"You {what}")
            if done.person_id == words.reader
            else f"{words.name(done.person_id)} {what}"
        )
        found.append(HandledCapture(capture, done, dotted(said, words.day(done.at))))
    return tuple(sorted(found, key=lambda h: h.change.at, reverse=True))


class Words:
    """Words for one reader's lines, as of the read; ``within`` is the project a page
    shows, which its lines then leave unnamed."""

    def __init__(
        self, read: TrackerRead, reader: UUID, within: UUID | None = None
    ) -> None:
        self.read = read
        self.names = read.names
        self.reader = reader
        self.within = within
        self.today = read.now.date()
        self.settled = settlements(read.changes)
        self.last_status: dict[UUID, TrackerChange] = {}
        # Only an applied change sets the current value. A settled or withdrawn one
        # applied, if at all, as a change of its own; an undone one has a newer change
        # that reverses it.
        for c in sorted(read.changes, key=lambda c: c.at):
            if c.field in {"status", "ref"} and c.state == "applied":
                self.last_status[c.record_id] = c

    def name(self, person_id: UUID | None) -> str:
        """A person's name; "The other" when not known."""
        return self.names.get(person_id, "The other") if person_id else "The other"

    def day(self, value: date) -> str:
        """A day in words; a time by the day it falls on in the read's time zone."""
        return day_of(value, self.read.now)

    def project_of(self, item: WorkItem) -> WorkItem | None:
        chain = [item, *ancestors(item, self.read.items)]
        return next((n for n in chain if n.type == "project"), None)

    def status_note(self, item: WorkItem) -> str | None:
        """Who last set the status, from what, and when: an agent's change, or the other
        person's change of the status. Nothing for the reader's own, a plain creation,
        or the import (the page says the import once)."""
        change = self.last_status.get(item.id)
        if change is None or change.actor_kind not in {"agent", "person"}:
            return None
        if change.actor_kind == "person" and (
            change.person_id == self.reader
            or change.field != "status"
            or change.old_value is None
        ):
            return None
        name = self.names.get(change.person_id) if change.person_id else None
        return dotted(change.author(name), change.source, self.day(change.at))

    def after(self, item: WorkItem) -> WorkItem | None:
        """The first unresolved item the item comes after."""
        return next(
            (
                self.read.items[b]
                for b in unresolved_blockers(self.read.tracker, item)
                if b in self.read.items
            ),
            None,
        )

    def asked(self, item: WorkItem) -> str | None:
        """The item's ask in words, unless its flag already says it."""
        if "waiting_overdue" in self.read.views[item.id].flags:
            return None
        return self.read.tracker.ask(item, self.today)

    def can_mark_done(self, item: WorkItem) -> bool:
        return (
            item.type == "task"
            and item.status == "open"
            and self.reader in needed_by(self.read, item)
        )

    def line(
        self, item: WorkItem, *details: str | None, badge: str | None = None
    ) -> Line:
        view = self.read.views[item.id]
        project = self.project_of(item)
        after = self.after(item)
        return Line(
            item=item,
            project=project,
            meta=dotted(
                project.title
                if project and project != item and project.id != self.within
                else None,
                *details,
            ),
            late=view.state == "late",
            badge=badge or _BADGES.get(view.state),
            waits=f"After: {after.title}" if after else None,
            after=after,
            after_project=self.project_of(after) if after else None,
            asked=self.asked(item),
            flag=view.note,
            status_note=self.status_note(item),
            can_mark_done=self.can_mark_done(item),
            can_answer=item.status == "proposed",
        )

    def next_date(self, item: WorkItem) -> tuple[str, date] | None:
        """The task's next date with its words: a due, a booking, or an unstarted start
        ("Was to start" once that passed)."""
        dates = self.read.tracker
        started = dates.date_of(item.id, "started") is not None
        start = dates.date_of(item.id, "start")
        found = [
            (words, value)
            for words, value in (
                ("Due", item.firm_due),
                ("Due", dates.date_of(item.id, "finish")),
                ("Booked", dates.date_of(item.id, "booked")),
                (
                    "Starts" if (start or date.max) >= self.today else "Was to start",
                    None if started else start,
                ),
            )
            if value is not None
        ]
        return min(found, key=itemgetter(1)) if found else None

    def dated(self, item: WorkItem) -> str | None:
        found = self.next_date(item)
        return f"{found[0]} {self.day(found[1])}" if found else None


type _Key = tuple[int, int, date, datetime, str]
# Needs you, in this order.
_LATE, _FLAGGED, _SOON, _PROPOSED, _OTHER = range(5)


def _task_key(words: Words, item: WorkItem) -> _Key:
    """Where a live task sits among the next things to do: late, flagged, dated soon,
    then the rest (those that most tasks wait on first)."""
    view = words.read.views[item.id]
    found = words.next_date(item)
    when = found[1] if found else None
    if view.state == "late":
        rank = _LATE
    elif view.flags:
        rank = _FLAGGED
    elif when is not None and when <= words.today + NEEDS_YOU_WITHIN:
        rank = _SOON
    else:
        rank = _OTHER
    waiting = tasks_waiting_on(words.read.tracker, item.id) if rank == _OTHER else 0
    return (rank, -waiting, when or date.max, item.created_at, item.title)


def _proposal(words: Words, item: WorkItem) -> tuple[_Key, Line]:
    key = (_PROPOSED, 0, date.max, item.created_at, item.title)
    return key, words.line(item, "Say yes or no")


def _needs_you(words: Words) -> list[Line]:
    read = words.read
    ranked = [
        (_task_key(words, item), words.line(item, words.dated(item)))
        for item in read.items.values()
        if words.reader in needs(read, item)
    ]
    ranked.extend(_proposal(words, i) for i in proposals_for(read, words.reader))
    return [line for _, line in sorted(ranked, key=itemgetter(0))]


def _chooser(words: Words, decision: WorkItem) -> UUID | None:
    """The one person who settled the decision, when one did."""
    found = words.settled.get(decision.id)
    return found.settled_by[0] if found and len(found.settled_by) == 1 else None


def _chose(words: Words, decision: WorkItem) -> str | None:
    """What a settled decision chose: its chosen options, else its outcome in words."""
    chosen = [
        o.title
        for o in words.read.tracker.children(decision.id)
        if o.status == "decided"
    ]
    return dotted(*chosen) or decision.outcome


def _decision_details(words: Words, decision: WorkItem) -> tuple[str | None, ...]:
    """An open decision's decide-by and how many tasks wait on it, in words."""
    view = words.read.views[decision.id]
    waiting = tasks_waiting_on(words.read.tracker, decision.id)
    return (
        f"Decide by {words.day(view.decide_by)}" if view.decide_by else None,
        count_of(waiting, "task waits on it", "tasks wait on it") if waiting else None,
    )


def _your_move(words: Words, decision: WorkItem) -> Line | None:
    """A Decided decision the other person chose, for the reader to confirm."""
    chooser = _chooser(words, decision)
    if chooser is None or chooser == words.reader:
        return None
    chose = _chose(words, decision)
    said = f"{words.names.get(chooser, 'The other')} chose {chose}" if chose else None
    details = _decision_details(words, decision)
    return words.line(decision, said, *details, badge="Your move")


def _decisions(words: Words) -> tuple[list[Line], list[Line], int]:
    """The reader's decisions to make now, the shared ones, and how many wait on
    other items."""
    read, reader = words.read, words.reader
    mine: list[tuple[tuple[int, date, str], Line]] = []
    ours: list[tuple[tuple[int, date, str], Line]] = []
    blocked = 0
    for d in read.items.values():
        if d.type != "decision":
            continue
        view = read.views[d.id]
        key = (
            -tasks_waiting_on(read.tracker, d.id),
            view.decide_by or date.max,
            d.title,
        )
        if d.status == "decided" and d.decided_by != NOT_RECORDED:
            if (move := _your_move(words, d)) is not None:
                mine.append((key, move))
            continue
        shared = d.decided_by in {None, NOT_RECORDED, BOTH}
        if d.status != "open" or not (shared or d.decided_by == str(reader)):
            continue
        if view.state == "blocked":
            blocked += 1
            continue
        line = words.line(d, *_decision_details(words, d))
        (ours if shared else mine).append((key, line))
    return (
        [line for _, line in sorted(mine, key=itemgetter(0))],
        [line for _, line in sorted(ours, key=itemgetter(0))],
        blocked,
    )


def _project_line(words: Words, project: WorkItem) -> ProjectLine:
    read = words.read
    view = read.views[project.id]
    tasks = [
        t
        for t in read.tracker.descendants(project.id)
        if t.type == "task"
        and t.status not in {"dropped", "merged", "proposed"}
        and read.views[t.id].state != "inactive"
    ]
    done = sum(1 for t in tasks if t.status == "done")
    if view.health == "not_known":
        health = "Not known: " + (
            count_of(view.undated, "task has no date", "tasks have no date")
            if view.undated
            else "no finish dates yet"
        )
    elif view.health == "at_risk" and view.forecast and project.target:
        health = f"At risk: the target is {words.day(project.target)}"
    else:
        health = _HEALTH.get(view.health or "")
    return ProjectLine(
        project=project,
        meta=dotted(
            _PROJECT_STATES.get(view.state),
            health,
            f"Forecast {words.day(view.forecast)}" if view.forecast else None,
        ),
        late=view.health == "late",
        done=done,
        total=len(tasks),
        progress=(
            f"{done} of {count_of(len(tasks), 'task', 'tasks')} done" if done else None
        ),
        flag=view.note,
    )


def _projects(words: Words, newest: PriorityList | None) -> tuple[ProjectGroup, ...]:
    """Each step of the list with its open projects, then the other open projects."""
    read = words.read
    open_projects = {
        i.id: i
        for i in read.items.values()
        if i.type == "project" and i.status in UNFINISHED_STATUSES
    }
    groups: list[ProjectGroup] = []
    listed: set[UUID] = set()
    for step in newest.steps if newest else ():
        named = [open_projects[i] for i in step.item_ids if i in open_projects]
        listed.update(p.id for p in named)
        groups.append(
            ProjectGroup(step.text, tuple(_project_line(words, p) for p in named))
        )
    order = {"underway": 0, "not_started": 1}
    rest = sorted(
        (p for p in open_projects.values() if p.id not in listed),
        key=lambda p: (
            order.get(read.views[p.id].state, 2),
            read.views[p.id].forecast or date.max,
            p.title,
        ),
    )
    if rest or not groups:
        heading = "Other projects" if groups else None
        groups.append(
            ProjectGroup(heading, tuple(_project_line(words, p) for p in rest))
        )
    return tuple(groups)


def _imported(words: Words) -> str | None:
    """One line for the open items whose status is still the import's."""
    stamps = [
        c
        for item_id, c in words.last_status.items()
        if c.actor_kind == "import"
        and (item := words.read.items.get(item_id)) is not None
        and item.status in UNFINISHED_STATUSES
    ]
    if not stamps:
        return None
    on = words.day(max(c.at for c in stamps))
    return (
        f"{count_of(len(stamps), 'status comes', 'statuses come')} from the import "
        f"of {on}, not yet checked."
    )


def _finished(words: Words) -> tuple[FinishedLine, ...]:
    """The Done projects, newest closed first: when a person or an agent closed each,
    and how many decisions and tasks it holds."""
    read = words.read
    lines: list[tuple[tuple[bool, float, str], FinishedLine]] = []
    for project in read.items.values():
        if project.type != "project" or project.status != "done":
            continue
        change = words.last_status.get(project.id)
        closed = (
            change.at
            if change is not None
            and change.field == "status"
            and change.new_value == "done"
            and change.actor_kind != "import"
            else None
        )
        held = [
            i
            for i in read.tracker.descendants(project.id)
            if i.status not in {"dropped", "merged"}
        ]
        decisions = sum(1 for i in held if i.type == "decision")
        tasks = sum(1 for i in held if i.type == "task")
        meta = dotted(
            f"Closed {words.day(closed)}" if closed else None,
            count_of(decisions, "decision", "decisions") if decisions else None,
            count_of(tasks, "task", "tasks") if tasks else None,
        )
        key = (closed is None, -closed.timestamp() if closed else 0, project.title)
        lines.append((key, FinishedLine(project, meta)))
    return tuple(line for _, line in sorted(lines, key=itemgetter(0)))


def _none_recorded(empty: Iterable[tuple[bool, str]]) -> str | None:
    named = [what for is_empty, what in empty if is_empty]
    return f"None recorded: {', '.join(named)}." if named else None


def _next_for(words: Words) -> str:
    """Work for the reader, with the next date on any of their open tasks."""
    upcoming = [
        found[1]
        for item in words.read.items.values()
        if item.type == "task"
        and item.status in UNFINISHED_STATUSES
        and words.reader in needed_by(words.read, item)
        and (found := words.next_date(item)) is not None
        and found[1] >= words.today
    ]
    return (
        f"work for you (your next date is {words.day(min(upcoming))})"
        if upcoming
        else "work for you"
    )


def _lines(
    words: Words, items: Iterable[WorkItem], details: Callable[[WorkItem], str | None]
) -> tuple[Line, ...]:
    return tuple(words.line(i, details(i)) for i in items)


async def first_view(
    uow: UnitOfWorkProtocol, person_id: UUID, read: TrackerRead | None = None
) -> FirstView:
    """The first view for one person; ``read`` is a tracker read the caller holds."""
    read = read or await read_tracker(uow)
    words = Words(read, person_id)
    captures = await uow.captures.list_all()
    lists = sorted(read.priority_lists, key=lambda lst: lst.written_at, reverse=True)
    newest = next(
        (lst for lst in lists if lst.writer_person_id == person_id), None
    ) or (lists[0] if lists else None)
    needs_you = _needs_you(words)
    mine, ours, blocked = _decisions(words)
    shown = {line.item.id for line in (*needs_you, *mine, *ours)}
    waits = waiting_on_others(read)
    waiting = _lines(
        words,
        [i for i in waits if i.id not in shown],
        lambda i: f"Expected {words.day(i.expect_by)}" if i.expect_by else None,
    )
    shown |= {line.item.id for line in waiting}
    due = firm_dues(read)
    reviewed = await agent_changes_for(uow, person_id)
    dues = _lines(
        words,
        [i for i in due if i.id not in shown],
        lambda i: (
            f"Due {words.day(i.firm_due)}, set by "
            f"{party_name(read, i.firm_due_set_by_party_id)}; a miss costs {i.miss_cost}"
            if i.firm_due
            else None
        ),
    )
    return FirstView(
        as_of=read.now,
        needs_you=tuple(needs_you),
        to_decide=tuple(mine),
        ours_to_decide=tuple(ours),
        blocked_decisions=(
            count_of(blocked, "more waits on other items", "more wait on other items")
            if blocked
            else None
        ),
        priority_list=newest,
        priority_note=(
            f"Projects follow {read.names.get(newest.writer_person_id, 'a')}'s priority "
            f"list of {words.day(newest.written_at)}."
            if newest
            else "No priority list orders the projects yet."
        ),
        projects=_projects(words, newest),
        waiting=waiting,
        firm_dues=dues,
        finished=_finished(words),
        none_recorded=_none_recorded(
            (
                (not needs_you, _next_for(words)),
                (not (mine or ours or blocked), "decisions for you"),
                (not waits, "waits on others"),
                (not due, "firm dues"),
            ),
        ),
        imported=_imported(words),
        agent_changes=len(reviewed),
        agent_line=agent_line([w.changes for w in reviewed], agent_runs(read.changes)),
        captures=_open_of(captures, person_id),
        others_captures=_others_captures(words, captures),
        handled_captures=_handled_captures(words, captures),
    )


@define(frozen=True, slots=True)
class ProjectRow:
    """One item on its project's page: its line, and what an opened task adds to it.

    ``facts`` are labels and values that add to the line; ``reason`` is why a closed
    task closed, when someone gave a reason. The line carries no status note: the
    item's history says who set its status.
    """

    line: Line
    facts: tuple[tuple[str, str], ...] = ()
    reason: str | None = None


@define(frozen=True, slots=True)
class ProjectPage:
    """One project for one reader: its line, owner and target in words, and the work
    under it as Next, Waiting, and settled (``settled_heading`` names that group)."""

    project: ProjectLine
    facts: str
    next: tuple[ProjectRow, ...]
    waiting: tuple[ProjectRow, ...]
    settled: tuple[ProjectRow, ...]
    settled_heading: str


_CLOSED_WORDS: Final = {
    "done": "Done",
    "dropped": "Dropped",
    "decided": "Decided",
    "final": "Decided",
}
_DATE_LABELS: Final[Mapping[DateKind, str]] = {
    "start": "Start",
    "finish": "Finish",
    "booked": "Booked",
    "started": "Started",
}


def _behind_a_choice(read: TrackerRead, item: WorkItem) -> bool:
    """Work under an option not chosen yet (or not chosen), unflagged: its decision's
    page shows it."""
    return not read.views[item.id].flags and any(
        a.type == "option" and a.status != "decided"
        for a in ancestors(item, read.items)
    )


def _facts(words: Words, item: WorkItem) -> tuple[tuple[str, str], ...]:
    """An open task's facts beyond its line, each with a label. A date the line names
    comes again only with its source, or with who set it and what a miss costs."""
    read = words.read
    blockers = [
        read.items[b].title
        for b in unresolved_blockers(read.tracker, item)
        if b in read.items
    ]
    places = [
        read.places[p.place_id].name for p in read.item_places if p.item_id == item.id
    ]
    dates = read.tracker.dates.get(item.id, {})
    starts_after = read.views[item.id].starts_after
    found = (
        ("Who", party_name(read, item.doer_party_id)),
        # The line names the first one.
        ("Also after", ", ".join(blockers[1:])),
        (
            "Expected",
            words.day(item.expect_by)
            if item.expect_by and "waiting_overdue" not in read.views[item.id].flags
            else None,
        ),
        ("Where", ", ".join(places)),
        *(
            (label, f"{words.day(d.value)} ({d.source})")
            for kind, label in _DATE_LABELS.items()
            if (d := dates.get(kind)) is not None and d.value
        ),
        ("Target", words.day(item.target) if item.target else None),
        (
            "Firm due",
            f"{words.day(item.firm_due)}, set by "
            f"{party_name(read, item.firm_due_set_by_party_id)}; "
            f"a miss costs {item.miss_cost}"
            if item.firm_due
            else None,
        ),
        (
            "Can start",
            f"After {words.day(starts_after)}"
            if starts_after and starts_after >= words.today
            else None,
        ),
    )
    return tuple((label, value) for label, value in found if value)


def _open_row(words: Words, line: Line) -> ProjectRow:
    return ProjectRow(
        evolve(line, status_note=None),
        _facts(words, line.item) if line.item.type == "task" else (),
    )


def _closed_row(words: Words, item: WorkItem) -> ProjectRow:
    """A settled item as its title and one line: what was chosen, then how and when it
    closed. The import does not know when, so its items carry no day."""
    change = words.last_status.get(item.id)
    if change is not None and (
        change.actor_kind == "import" or change.new_value != item.status
    ):
        change = None
    closed = _CLOSED_WORDS[item.status]
    return ProjectRow(
        Line(
            item=item,
            project=words.project_of(item),
            meta=dotted(
                _chose(words, item) if item.type == "decision" else None,
                f"{closed} {words.day(change.at)}" if change else closed,
            ),
            flag=words.read.views[item.id].note,
        ),
        reason=given_reason(change.why) if change else None,
    )


def _settled_heading(settled: list[WorkItem]) -> str:
    kinds = {i.type == "decision" for i in settled}
    if kinds == {True}:
        return "Decided"
    return "Done" if kinds == {False} else "Decided and done"


type _Place = tuple[bool, _Key, Line]


def _open_decision(words: Words, item: WorkItem) -> _Place:
    """Where an open or Decided decision sits: next (``True``) or waiting."""
    view = words.read.views[item.id]
    details = _decision_details(words, item)
    when = view.decide_by or date.max
    soon = when <= words.today + NEEDS_YOU_WITHIN or item.status == "decided"
    waiting = tasks_waiting_on(words.read.tracker, item.id)
    key = (_SOON if soon else _OTHER, -waiting, when, item.created_at, item.title)
    if item.status == "decided" and _chooser(words, item) == words.reader:
        other = next((n for p, n in words.names.items() if p != words.reader), "")
        line = words.line(item, _chose(words, item), *details)
        return False, key, evolve(line, waits=f"Waits on {other} to confirm")
    if item.status == "decided":
        move = _your_move(words, item) or words.line(
            item, _chose(words, item), *details, badge="Your move"
        )
        return True, key, move
    return view.state not in {"blocked", "on_hold"}, key, words.line(item, *details)


def _open_task(words: Words, item: WorkItem) -> _Place:
    """Where a task sits: next, in the first view's order, or waiting, by date."""
    view = words.read.views[item.id]
    line = evolve(
        words.line(item, words.dated(item)), can_mark_done=item.status == "open"
    )
    if view.state not in {"blocked", "waiting", "on_hold"} or view.flags:
        return True, _task_key(words, item), line
    when = (words.next_date(item) or ("", date.max))[1]
    return False, (_OTHER, 0, when, item.created_at, item.title), line


def project_page(read: TrackerRead, reader: UUID, project_id: UUID) -> ProjectPage:
    """The project page's rule: proposals, open decisions, and live tasks the reader
    can move now are Next, in the first view's order; blocked, waiting, and on-hold
    work, and decisions that wait on the other's confirmation, are Waiting; settled
    work is last, newest first. Options and work behind a pending choice show on their
    decision's page."""
    project = read.items.get(project_id)
    if project is None or project.type != "project":
        raise NotFoundError("No such project")
    words = Words(read, reader, project_id)
    places: list[_Place] = []
    settled: list[WorkItem] = []
    for item in read.tracker.descendants(project_id):
        if (
            item.type == "option"
            or item.status == "merged"
            or _behind_a_choice(read, item)
        ):
            continue
        if item.status == "proposed":
            places.append((True, *_proposal(words, item)))
        elif item.status in _CLOSED_WORDS and (
            item.status != "decided" or item.decided_by == NOT_RECORDED
        ):
            settled.append(item)
        elif item.type == "decision":
            places.append(_open_decision(words, item))
        else:
            places.append(_open_task(words, item))
    places.sort(key=itemgetter(1))
    last = words.last_status
    settled.sort(
        key=lambda i: last[i.id].at if i.id in last else i.created_at, reverse=True
    )
    owner = project.owner_person_id
    return ProjectPage(
        project=_project_line(words, project),
        facts=dotted(
            f"Owner {read.names.get(owner, 'not known')}" if owner else None,
            f"Target {words.day(project.target)}" if project.target else None,
        ),
        next=tuple(_open_row(words, line) for ahead, _, line in places if ahead),
        waiting=tuple(_open_row(words, line) for ahead, _, line in places if not ahead),
        settled=tuple(_closed_row(words, i) for i in settled),
        settled_heading=_settled_heading(settled),
    )
