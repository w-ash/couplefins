"""The first view: what needs one person, then where each project stands.

The rule, in order; the page shows it as served:

1. Needs you. The tasks that need the reader now (``needs``: a date of theirs passed
   or is near, or an ask is due to be chased), late first, then flagged, then by date;
   then Proposed items for the reader to say yes or no to (theirs, or with no owner).
   Other ready or underway work needs no one and shows under its project. The page
   shows five lines and a count of the rest. The reader marks their open task done from
   its line. The Dashboard's Home card and the daily notice read this section.
2. To decide. Open decisions the reader can make now, those that most tasks wait on
   first: the ones the reader decides alone, and decided ones that wait on the reader's
   confirmation ("Your move"). Shared open decisions (either or both decide) are one
   "Ours to decide" line that opens to the list; blocked decisions are a count.
3. Projects. Every open project with its status, its forecast, and a bar of its tasks
   done, in order of phase, then priority (must, should, could, won't), then underway
   first, then by forecast. A project with no phase or no priority comes after those
   with one.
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

from src.application.use_cases._shared.home_writes import CAPTURE
from src.application.use_cases.home.history import day_of, dotted, given_reason
from src.application.use_cases.home.reads import (
    SETTLED,
    HomeRead,
    Settlement,
    read_home,
)
from src.application.use_cases.home.undo import agent_changes_for, handling
from src.domain.entities.home import (
    BOTH,
    NOT_RECORDED,
    PRIORITIES,
    UNFINISHED_STATUSES,
    Capture,
    Change,
    DateKind,
    Item,
    ancestors,
    owner_of,
    people_of,
)
from src.domain.exceptions import NotFoundError
from src.domain.home_runs import AgentRun, RunKey, agent_runs, folded_runs
from src.domain.home_status import (
    day_text,
    tasks_waiting_on,
    unresolved_blockers,
)
from src.domain.home_tiers import done_refusal
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol

# Lines a notice section shows, and folded agent runs a line names, before it counts
# the rest.
NOTICE_LINES: Final = 3
# The longest title a notice line shows whole; a longer one is cut at a word.
ONE_LINE: Final = 60
# How far ahead a task's date needs its people now.
NEEDS_YOU_WITHIN: Final = timedelta(days=14)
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
    ``reminds`` whether the reader is needed on it, an open task (``Words.reminds``);
    ``can_mark_done`` whether the reader also marks it done here (``may_be_done``);
    ``can_answer`` whether it is a proposal to say yes or no to.
    """

    item: Item
    project: Item | None
    meta: str
    late: bool = False
    badge: str | None = None
    waits: str | None = None
    after: Item | None = None
    after_project: Item | None = None
    asked: str | None = None
    flag: str | None = None
    status_note: str | None = None
    can_mark_done: bool = False
    can_answer: bool = False
    reminds: bool = False


@define(frozen=True, slots=True)
class ProjectLine:
    """An open project: its status and forecast in words, and its tasks done of all.
    ``progress`` words the tasks done, and is None until a task is done."""

    project: Item
    meta: str
    late: bool
    done: int
    total: int
    progress: str | None
    flag: str | None


@define(frozen=True, slots=True)
class FinishedLine:
    """A Done project: when it was closed, if known, and what it holds, in words."""

    project: Item
    meta: str


@define(frozen=True, slots=True)
class OthersCaptures:
    """The other person's open captures behind one line ("3 of Bob's to file");
    ``whose`` marks each of them ("Bob's")."""

    line: str
    whose: str
    captures: tuple[Capture, ...]


@define(frozen=True, slots=True)
class HandledCapture:
    """A capture one person filed or dismissed for the other within
    ``HANDLED_WITHIN``: the change that did it, which either of them undoes, and what
    was done in words."""

    capture: Capture
    change: Change
    words: str


@define(frozen=True, slots=True)
class FirstView:
    as_of: datetime
    needs_you: tuple[Line, ...]
    to_decide: tuple[Line, ...]
    ours_to_decide: tuple[Line, ...]
    # The decisions left out because they wait on other items, in words.
    blocked_decisions: str | None
    projects: tuple[ProjectLine, ...]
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
    captures: tuple[Capture, ...]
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
    writes: Sequence[Sequence[Change]], runs: dict[UUID, RunKey]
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


def needed_by(read: HomeRead, item: Item) -> list[UUID]:
    """The people an item needs when it needs anyone: its owner (its own, else the
    nearest up its parents), who answers for it, and the people its doer stands for.
    Each of them marks it done."""
    owner = owner_of(item, read.items)
    doer = read.parties.get(item.doer_party_id) if item.doer_party_id else None
    doers = people_of(doer, read.parties.values()) if doer else []
    return [*([owner] if owner else []), *(p for p in doers if p != owner)]


def asker(read: HomeRead, item: Item) -> UUID | None:
    """The person who asked for what the item waits on, when the record says: the
    author of the newest applied change to its ask, or the person an agent asked for."""
    last = read.last_ask.get(item.id)
    if last is None:
        return None
    return last.person_id if last.actor_kind == "person" else last.for_person_id


def _date_needs(read: HomeRead, item: Item) -> bool:
    """Whether a date of the task needs its people: one passed (it is late, or a
    planned date passed unconfirmed), its start (until started) or finish is within 14
    days, or its firm due is within 14 days or its lead time."""
    view = read.views[item.id]
    if view.state == "late" or "not_confirmed" in view.flags:
        return True
    home, today = read.home, read.now.date()
    start = None if home.date_of(item.id, "started") else home.date_of(item.id, "start")
    if any(
        d is not None and d <= today + NEEDS_YOU_WITHIN
        for d in (start, home.date_of(item.id, "finish"))
    ):
        return True
    lead = max(NEEDS_YOU_WITHIN, timedelta(days=item.lead_time_days or 0))
    return item.firm_due is not None and item.firm_due <= today + lead


def needs(read: HomeRead, item: Item) -> frozenset[UUID]:
    """The people a task needs now: the one rule for Needs you, the Dashboard's Home
    card, the daily notice, and its phone list.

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


def proposals_for(read: HomeRead, person_id: UUID) -> list[Item]:
    """Proposed items for a person to say yes or no to: theirs, or with no owner."""
    return [
        i
        for i in read.items.values()
        if i.status == "proposed" and owner_of(i, read.items) in {person_id, None}
    ]


def firm_dues(read: HomeRead) -> list[Item]:
    """Open items with a firm due, soonest first."""
    return sorted(
        (
            i
            for i in read.items.values()
            if i.status in UNFINISHED_STATUSES and i.firm_due
        ),
        key=lambda i: (i.firm_due or date.max, i.title),
    )


def waiting_on_others(read: HomeRead) -> list[Item]:
    """Open items waiting on a party: flagged ones first, then the longest asked."""
    return sorted(
        (
            i
            for i in read.items.values()
            if i.status in UNFINISHED_STATUSES and i.waiting_on_party_id is not None
        ),
        key=lambda i: (not read.views[i.id].flags, i.asked_on or date.max, i.title),
    )


def party_name(read: HomeRead, party_id: UUID | None) -> str | None:
    party = read.parties.get(party_id) if party_id else None
    return party.name if party else None


def decider(read: HomeRead, decision: Item, settled: Settlement | None) -> str:
    """Who decides a decision not yet settled, by its rule ("Either of us decides",
    "Bob decides", "Both of us decide"). Who decided a settled one: the people who
    settled it, else its recorded decider ("Decided by Alice · Dec 3", "Decided by both
    of us"); "Decider not recorded" when neither names anyone. The date is the newest
    settling by a person, never the import's."""
    names, rule = read.names, decision.decided_by
    if decision.status not in SETTLED:
        if rule == BOTH:
            return "Both of us decide"
        if rule is None or rule == NOT_RECORDED:
            return "Either of us decides"
        return f"{names.get(UUID(rule), 'One of us')} decides"
    found = decided_by(read, decision, settled)
    if found is None:
        return "Decider not recorded"
    person, day = found
    who = names.get(person, "one of us") if person else "both of us"
    return dotted(f"Decided by {who}", day)


def decided_by(
    read: HomeRead, decision: Item, settled: Settlement | None
) -> tuple[UUID | None, str | None] | None:
    """Who decided a settled decision, the one person (None for both of us): the
    people who settled it, else its recorded decider; and the newest day a person
    settled it, in words. None when neither names anyone."""
    rule = decision.decided_by
    people = settled.settled_by if settled else ()
    if len(people) > 1 or (not people and rule == BOTH):
        person = None
    elif people:
        person = people[0]
    elif rule is not None and rule != NOT_RECORDED:
        person = UUID(rule)
    else:
        return None
    when = settled.at if settled else None
    day = (
        day_text(when.astimezone(read.now.tzinfo).date(), read.now.date())
        if when
        else None
    )
    return person, day


def _open_of(captures: Iterable[Capture], person_id: UUID) -> tuple[Capture, ...]:
    return tuple(c for c in captures if c.person_id == person_id and c.is_open)


async def open_captures(
    uow: UnitOfWorkProtocol, person_id: UUID
) -> tuple[Capture, ...]:
    """One person's captures from the daily notice that wait to be filed or dismissed."""
    return _open_of(await uow.captures.list_all(), person_id)


def _others_captures(
    words: Words, captures: Sequence[Capture]
) -> OthersCaptures | None:
    """The other person's open captures, behind one line."""
    other = next((p for p in words.names if p != words.reader), None)
    others = _open_of(captures, other) if other else ()
    if not others:
        return None
    whose = f"{words.name(other)}'s"
    return OthersCaptures(f"{len(others)} of {whose} to file", whose, others)


def _handled_captures(
    words: Words, captures: Iterable[Capture], recent: Sequence[Change]
) -> tuple[HandledCapture, ...]:
    """The captures one person filed or dismissed for the other, where the reader is
    one of the two, newest first. ``recent`` holds every change (oldest first) since
    ``HANDLED_WITHIN`` before the read to a capture: a capture handled before that
    does not show."""
    read = words.read
    newest_first: dict[UUID, list[Change]] = {}
    for c in reversed(recent):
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
        self, read: HomeRead, reader: UUID, within: UUID | None = None
    ) -> None:
        self.read = read
        self.names = read.names
        self.reader = reader
        self.within = within
        self.today = read.now.date()
        self.settled = read.settled
        self.last_status = read.last_status

    def name(self, person_id: UUID | None) -> str:
        """A person's name; "The other" when not known."""
        return self.names.get(person_id, "The other") if person_id else "The other"

    def day(self, value: date) -> str:
        """A day in words; a time by the day it falls on in the read's time zone."""
        return day_of(value, self.read.now)

    def project_of(self, item: Item) -> Item | None:
        chain = [item, *ancestors(item, self.read.items)]
        return next((n for n in chain if n.type == "project"), None)

    def status_note(self, item: Item) -> str | None:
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

    def after(self, item: Item) -> Item | None:
        """The first unresolved item the item comes after."""
        return next(
            (
                self.read.items[b]
                for b in unresolved_blockers(self.read.home, item)
                if b in self.read.items
            ),
            None,
        )

    def asked(self, item: Item) -> str | None:
        """The item's ask in words, unless its flag already says it."""
        if "waiting_overdue" in self.read.views[item.id].flags:
            return None
        return self.read.home.ask(item, self.today)

    def reminds(self, item: Item) -> bool:
        """Whether the reader is needed on this open task: their notice reminds them
        of it, whatever is open under it."""
        return (
            item.type == "task"
            and item.status == "open"
            and self.reader in needed_by(self.read, item)
        )

    def line(self, item: Item, *details: str | None, badge: str | None = None) -> Line:
        view = self.read.views[item.id]
        project = self.project_of(item)
        after = self.after(item)
        reminds = self.reminds(item)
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
            can_mark_done=reminds and may_be_done(self.read, item),
            reminds=reminds,
            can_answer=item.status == "proposed",
        )

    def next_date(self, item: Item) -> tuple[str, date] | None:
        """The task's next date with its words: a due, a booking, or an unstarted start
        ("Was to start" once that passed)."""
        dates = self.read.home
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

    def dated(self, item: Item) -> str | None:
        found = self.next_date(item)
        return f"{found[0]} {self.day(found[1])}" if found else None


type _Key = tuple[int, int, date, datetime, str]
# Needs you, in this order.
_LATE, _FLAGGED, _SOON, _PROPOSED, _OTHER = range(5)


def task_key(words: Words, item: Item) -> _Key:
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
    waiting = tasks_waiting_on(words.read.home, item.id) if rank == _OTHER else 0
    return (rank, -waiting, when or date.max, item.created_at, item.title)


def _proposal(words: Words, item: Item) -> tuple[_Key, Line]:
    key = (_PROPOSED, 0, date.max, item.created_at, item.title)
    return key, words.line(item, "Say yes or no")


def needs_you_lines(words: Words) -> list[Line]:
    read = words.read
    ranked = [
        (task_key(words, item), words.line(item, words.dated(item)))
        for item in read.items.values()
        if words.reader in needs(read, item)
    ]
    ranked.extend(_proposal(words, i) for i in proposals_for(read, words.reader))
    return [line for _, line in sorted(ranked, key=itemgetter(0))]


def chooser(words: Words, decision: Item) -> UUID | None:
    """The one person who settled the decision, when one did."""
    found = words.settled.get(decision.id)
    return found.settled_by[0] if found and len(found.settled_by) == 1 else None


def chose(words: Words, decision: Item) -> str | None:
    """What a settled decision chose: its chosen options, else its outcome in words."""
    chosen = [
        o.title for o in words.read.home.children(decision.id) if o.status == "decided"
    ]
    return dotted(*chosen) or decision.outcome


def decision_details(words: Words, decision: Item) -> tuple[str | None, ...]:
    """An open decision's decide-by and how many tasks wait on it, in words."""
    view = words.read.views[decision.id]
    waiting = tasks_waiting_on(words.read.home, decision.id)
    return (
        f"Decide by {words.day(view.decide_by)}" if view.decide_by else None,
        count_of(waiting, "task waits on it", "tasks wait on it") if waiting else None,
    )


def who_chose(words: Words, decision: Item) -> str | None:
    """Who chose what on a Decided decision the other person chose ("Bob chose
    White"), empty when the choice names nothing; None when the reader chose it, or
    no one person did."""
    by = chooser(words, decision)
    if by is None or by == words.reader:
        return None
    what = chose(words, decision)
    return f"{words.names.get(by, 'The other')} chose {what}" if what else ""


def _your_move(words: Words, decision: Item) -> Line | None:
    """A Decided decision the other person chose, for the reader to confirm."""
    said = who_chose(words, decision)
    if said is None:
        return None
    details = decision_details(words, decision)
    return words.line(decision, said or None, *details, badge="Your move")


def decisions_for(words: Words) -> tuple[list[Line], list[Line], int]:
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
            -tasks_waiting_on(read.home, d.id),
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
        line = words.line(d, *decision_details(words, d))
        (ours if shared else mine).append((key, line))
    return (
        [line for _, line in sorted(mine, key=itemgetter(0))],
        [line for _, line in sorted(ours, key=itemgetter(0))],
        blocked,
    )


def project_tasks(read: HomeRead, project: Item) -> list[Item]:
    """The tasks a project's progress counts: live ones under it, not dropped, merged,
    or Proposed, and not behind a pending choice."""
    return [
        t
        for t in read.home.descendants(project.id)
        if t.type == "task"
        and t.status not in {"dropped", "merged", "proposed"}
        and read.views[t.id].state != "inactive"
    ]


def progress_of(read: HomeRead, project: Item) -> tuple[int, int]:
    """The project's tasks done, and all its tasks (``project_tasks``)."""
    tasks = project_tasks(read, project)
    return sum(1 for t in tasks if t.status == "done"), len(tasks)


def health_reason(words: Words, project: Item) -> str | None:
    """Why the project's health is not known ("3 tasks have no date") or at risk ("the
    target is Feb 20"); None for any other health."""
    view = words.read.views[project.id]
    if view.health == "not_known":
        return (
            count_of(view.undated, "task has no date", "tasks have no date")
            if view.undated
            else "no finish dates yet"
        )
    if view.health == "at_risk" and view.forecast and project.target:
        return f"the target is {words.day(project.target)}"
    return None


def health_words(words: Words, project: Item) -> str | None:
    """The project's health in words, with its reason where it has one ("Not known: 3
    tasks have no date", "At risk: the target is Feb 20"), as the first view and the
    notice say it; the pages' words are ``cells.health_cell``. None when late (the
    badge says it) or closed."""
    health = words.read.views[project.id].health
    reason = health_reason(words, project)
    if health == "not_known":
        return f"Not known: {reason}"
    if reason:
        return f"At risk: {reason}"
    return _HEALTH.get(health or "")


def _project_line(words: Words, project: Item) -> ProjectLine:
    view = words.read.views[project.id]
    done, total = progress_of(words.read, project)
    return ProjectLine(
        project=project,
        meta=dotted(
            _PROJECT_STATES.get(view.state),
            health_words(words, project),
            f"Forecast {words.day(view.forecast)}" if view.forecast else None,
        ),
        late=view.health == "late",
        done=done,
        total=total,
        progress=f"{done} of {count_of(total, 'task', 'tasks')} done" if done else None,
        flag=view.note,
    )


def project_key(read: HomeRead) -> Callable[[Item], tuple[object, ...]]:
    """Where a project sits among the projects: by phase, then priority, then underway
    first, then forecast, then title. One with no phase or no priority comes after
    those with one."""
    phase_rank = {p.id: n for n, p in enumerate(read.phases)}
    last = len(phase_rank)
    state_rank = {"underway": 0, "not_started": 1}

    def key(p: Item) -> tuple[object, ...]:
        return (
            phase_rank.get(p.phase_id, last) if p.phase_id else last,
            PRIORITIES.index(p.priority) if p.priority else len(PRIORITIES),
            state_rank.get(read.views[p.id].state, 2),
            read.views[p.id].forecast or date.max,
            p.title,
        )

    return key


def _projects(words: Words) -> tuple[ProjectLine, ...]:
    """The open projects by phase, then priority, then underway first, then forecast."""
    read = words.read
    projects = sorted(
        (
            i
            for i in read.items.values()
            if i.type == "project" and i.status in UNFINISHED_STATUSES
        ),
        key=project_key(read),
    )
    return tuple(_project_line(words, p) for p in projects)


def unchecked_imports(words: Words) -> tuple[int, str] | None:
    """How many open items have a status that is still the import's, and the day of
    the newest such import in words; None when none has."""
    stamps = [
        c
        for item_id, c in words.last_status.items()
        if c.actor_kind == "import"
        and (item := words.read.items.get(item_id)) is not None
        and item.status in UNFINISHED_STATUSES
    ]
    if not stamps:
        return None
    return len(stamps), words.day(max(c.at for c in stamps))


def imported_line(words: Words) -> str | None:
    """One line for the open items whose status is still the import's, as the first
    view and the notice say it; the pages' words are ``pages._imported``."""
    found = unchecked_imports(words)
    if found is None:
        return None
    n, on = found
    return (
        f"{count_of(n, 'status comes', 'statuses come')} from the import "
        f"of {on}, not yet checked."
    )


def closing(words: Words, item: Item) -> Change | None:
    """The change that gave a closed or settled item its status now, when a person or
    an agent made it; None when the import did, or the record does not say."""
    change = words.last_status.get(item.id)
    if (
        change is None
        or change.field != "status"
        or change.actor_kind == "import"
        or change.new_value != item.status
    ):
        return None
    return change


def holds_words(read: HomeRead, project: Item) -> str:
    """How many decisions and tasks a project holds, not dropped or merged, in words."""
    held = [
        i
        for i in read.home.descendants(project.id)
        if i.status not in {"dropped", "merged"}
    ]
    decisions = sum(1 for i in held if i.type == "decision")
    tasks = sum(1 for i in held if i.type == "task")
    return dotted(
        count_of(decisions, "decision", "decisions") if decisions else None,
        count_of(tasks, "task", "tasks") if tasks else None,
    )


def _finished(words: Words) -> tuple[FinishedLine, ...]:
    """The Done projects, newest closed first: when a person or an agent closed each,
    and how many decisions and tasks it holds."""
    read = words.read
    lines: list[tuple[tuple[bool, float, str], FinishedLine]] = []
    for project in read.items.values():
        if project.type != "project" or project.status != "done":
            continue
        change = closing(words, project)
        closed = change.at if change else None
        meta = dotted(
            f"Closed {words.day(closed)}" if closed else None,
            holds_words(read, project),
        )
        key = (closed is None, -closed.timestamp() if closed else 0, project.title)
        lines.append((key, FinishedLine(project, meta)))
    return tuple(line for _, line in sorted(lines, key=itemgetter(0)))


def _none_recorded(empty: Iterable[tuple[bool, str]]) -> str | None:
    named = [what for is_empty, what in empty if is_empty]
    return f"None recorded: {', '.join(named)}." if named else None


def next_date_for(words: Words) -> date | None:
    """The next date, today or later, on any open task the reader is needed by."""
    upcoming = [
        found[1]
        for item in words.read.items.values()
        if item.type == "task"
        and item.status in UNFINISHED_STATUSES
        and words.reader in needed_by(words.read, item)
        and (found := words.next_date(item)) is not None
        and found[1] >= words.today
    ]
    return min(upcoming, default=None)


def next_for(words: Words) -> str:
    """Work for the reader, with the next date on any of their open tasks."""
    day = next_date_for(words)
    return (
        f"work for you (your next date is {words.day(day)})" if day else "work for you"
    )


def _lines(
    words: Words, items: Iterable[Item], details: Callable[[Item], str | None]
) -> tuple[Line, ...]:
    return tuple(words.line(i, details(i)) for i in items)


async def first_view(
    uow: UnitOfWorkProtocol, person_id: UUID, read: HomeRead | None = None
) -> FirstView:
    """The first view for one person; ``read`` is a home read the caller holds."""
    read = read or await read_home(uow)
    words = Words(read, person_id)
    captures = await uow.captures.list_all()
    needs_you = needs_you_lines(words)
    mine, ours, blocked = decisions_for(words)
    shown = {line.item.id for line in (*needs_you, *mine, *ours)}
    waits = waiting_on_others(read)
    waiting = _lines(
        words,
        [i for i in waits if i.id not in shown],
        lambda i: f"Expected {words.day(i.expect_by)}" if i.expect_by else None,
    )
    shown |= {line.item.id for line in waiting}
    due = firm_dues(read)
    agents = await uow.changes.list_by_actor("agent")
    reviewed = await agent_changes_for(uow, person_id, agents, read.items)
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
        projects=_projects(words),
        waiting=waiting,
        firm_dues=dues,
        finished=_finished(words),
        none_recorded=_none_recorded(
            (
                (not needs_you, next_for(words)),
                (not (mine or ours or blocked), "decisions for you"),
                (not waits, "waits on others"),
                (not due, "firm dues"),
            ),
        ),
        imported=imported_line(words),
        agent_changes=len(reviewed),
        agent_line=agent_line([w.changes for w in reviewed], agent_runs(agents)),
        captures=_open_of(captures, person_id),
        others_captures=_others_captures(words, captures),
        handled_captures=_handled_captures(
            words,
            captures,
            await uow.changes.list_since(read.now - HANDLED_WITHIN, CAPTURE),
        ),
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
DATE_LABELS: Final[Mapping[DateKind, str]] = {
    "start": "Start",
    "finish": "Finish",
    "booked": "Booked",
    "started": "Started",
}


def may_be_done(read: HomeRead, item: Item) -> bool:
    """Whether a write may set the item done now (``done_refusal``): what the pages
    offer, as the mark, an action, or a status choice."""
    return done_refusal(read.home.descendants(item.id)) is None


def behind_a_choice(read: HomeRead, item: Item) -> bool:
    """Work under an option not chosen yet (or not chosen), unflagged: its decision's
    page shows it."""
    return not read.views[item.id].flags and any(
        a.type == "option" and a.status != "decided"
        for a in ancestors(item, read.items)
    )


def _facts(words: Words, item: Item) -> tuple[tuple[str, str], ...]:
    """An open task's facts beyond its line, each with a label. A date the line names
    comes again only with its source, or with who set it and what a miss costs."""
    read = words.read
    blockers = [
        read.items[b].title
        for b in unresolved_blockers(read.home, item)
        if b in read.items
    ]
    places = [
        read.places[p.place_id].name for p in read.item_places if p.item_id == item.id
    ]
    dates = read.home.dates.get(item.id, {})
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
            for kind, label in DATE_LABELS.items()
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


def _closed_row(words: Words, item: Item) -> ProjectRow:
    """A settled item as its title and one line: what was chosen, then how and when it
    closed. The import does not know when, so its items carry no day."""
    change = closing(words, item)
    closed = _CLOSED_WORDS[item.status]
    return ProjectRow(
        Line(
            item=item,
            project=words.project_of(item),
            meta=dotted(
                chose(words, item) if item.type == "decision" else None,
                f"{closed} {words.day(change.at)}" if change else closed,
            ),
            flag=words.read.views[item.id].note,
        ),
        reason=given_reason(change.why) if change else None,
    )


def _settled_heading(settled: list[Item]) -> str:
    kinds = {i.type == "decision" for i in settled}
    if kinds == {True}:
        return "Decided"
    return "Done" if kinds == {False} else "Decided and done"


type _Place = tuple[bool, _Key, Line]


def _open_decision(words: Words, item: Item) -> _Place:
    """Where an open or Decided decision sits: next (``True``) or waiting."""
    view = words.read.views[item.id]
    details = decision_details(words, item)
    when = view.decide_by or date.max
    soon = when <= words.today + NEEDS_YOU_WITHIN or item.status == "decided"
    waiting = tasks_waiting_on(words.read.home, item.id)
    key = (_SOON if soon else _OTHER, -waiting, when, item.created_at, item.title)
    if item.status == "decided" and chooser(words, item) == words.reader:
        other = next((n for p, n in words.names.items() if p != words.reader), "")
        line = words.line(item, chose(words, item), *details)
        return False, key, evolve(line, waits=f"Waits on {other} to confirm")
    if item.status == "decided":
        move = _your_move(words, item) or words.line(
            item, chose(words, item), *details, badge="Your move"
        )
        return True, key, move
    return view.state not in {"blocked", "on_hold"}, key, words.line(item, *details)


def open_task(words: Words, item: Item) -> _Place:
    """Where a task sits: next, in the first view's order, or waiting, by date."""
    view = words.read.views[item.id]
    line = evolve(
        words.line(item, words.dated(item)),
        can_mark_done=item.status == "open" and may_be_done(words.read, item),
    )
    if view.state not in {"blocked", "waiting", "on_hold"} or view.flags:
        return True, task_key(words, item), line
    when = (words.next_date(item) or ("", date.max))[1]
    return False, (_OTHER, 0, when, item.created_at, item.title), line


def project_page(read: HomeRead, reader: UUID, project_id: UUID) -> ProjectPage:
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
    settled: list[Item] = []
    for item in read.home.descendants(project_id):
        if (
            item.type == "option"
            or item.status == "merged"
            or behind_a_choice(read, item)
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
            places.append(open_task(words, item))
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
