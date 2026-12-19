"""The first view: what needs one person, in lines the daily notice reads.

1. Needs you. The tasks that need the reader now (``needs``: a date of theirs passed
   or is near, or an ask is due to be chased), late first, then flagged, then by date;
   then Proposed items for the reader to say yes or no to (theirs, or with no owner).
   The Dashboard's Home card, the Needs you page, and the daily notice read this
   section.
2. To decide. Open decisions the reader can make now, those that most tasks wait on
   first: the ones the reader decides alone, and decided ones that wait on the reader's
   confirmation ("Your move"). Shared open decisions (either or both decide) come
   apart, as "Ours to decide".
3. The reader's agent changes to review, and their open captures, each in one line.

A line says what it waits on ("After: <item>", "Waits on <party>, asked <date>"), and a
flag names the date that passed and the next step.
"""

from collections.abc import Callable, Mapping, Sequence
from datetime import date, datetime, timedelta
from operator import itemgetter
from typing import Final
from uuid import UUID

from attrs import define

from src.application.use_cases.home.history import day_of, dotted
from src.application.use_cases.home.reads import (
    HomeRead,
    Settlement,
)
from src.application.use_cases.home.undo import agent_changes_for
from src.domain.entities.home import (
    BOTH,
    NOT_RECORDED,
    PRIORITIES,
    UNFINISHED_STATUSES,
    Capture,
    Change,
    DateKind,
    Item,
    ItemStatus,
    ancestors,
    owner_of,
    parent_refusal,
    people_of,
)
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
# Who made an agent change whose token has no name.
ANY_AGENT: Final = "An agent"
# How far ahead a task's date needs its people now.
NEEDS_YOU_WITHIN: Final = timedelta(days=14)


@define(frozen=True, slots=True)
class Line:
    """One item on the first view, in words.

    ``meta`` is its project and dates; ``waits`` the item it comes after; ``asked`` its
    ask ("Waits on <party>, asked <date>") unless its flag says it; ``flag`` its flags
    in words; ``reminds`` whether the reader is needed on it, an open task (``Words.reminds``);
    ``can_mark_done`` whether the reader also marks it done here (``may_set``);
    ``can_answer`` whether it is a proposal to say yes or no to.
    """

    item: Item
    meta: str
    late: bool = False
    waits: str | None = None
    asked: str | None = None
    flag: str | None = None
    can_mark_done: bool = False
    can_answer: bool = False
    reminds: bool = False


@define(frozen=True, slots=True)
class FirstView:
    needs_you: tuple[Line, ...]
    to_decide: tuple[Line, ...]
    ours_to_decide: tuple[Line, ...]
    agent_changes: int
    # The agent changes to review in words (``agent_line``); None when there are none.
    agent_line: str | None
    # The reader's open captures.
    captures: tuple[Capture, ...]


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
    who = run.key.token_name or ANY_AGENT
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


def party_name(read: HomeRead, party_id: UUID | None) -> str | None:
    party = read.parties.get(party_id) if party_id else None
    return party.name if party else None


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


async def open_captures(
    uow: UnitOfWorkProtocol, person_id: UUID
) -> tuple[Capture, ...]:
    """One person's captures from the daily notice that wait to be filed or dismissed."""
    captures = await uow.captures.list_all()
    return tuple(c for c in captures if c.person_id == person_id and c.is_open)


class Words:
    """Words for one reader's lines, as of the read."""

    def __init__(self, read: HomeRead, reader: UUID) -> None:
        self.read = read
        self.names = read.names
        self.reader = reader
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

    def line(self, item: Item, *details: str | None) -> Line:
        view = self.read.views[item.id]
        project = self.project_of(item)
        after = self.after(item)
        reminds = self.reminds(item)
        return Line(
            item=item,
            meta=dotted(
                project.title if project and project != item else None,
                *details,
            ),
            late=view.state == "late",
            waits=f"After: {after.title}" if after else None,
            asked=self.asked(item),
            flag=view.note,
            can_mark_done=reminds and may_set(self.read, item, "done"),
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
    return words.line(decision, said or None, *details)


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


async def first_view(
    uow: UnitOfWorkProtocol, person_id: UUID, read: HomeRead
) -> FirstView:
    """The first view for one person, from a home read the caller holds."""
    words = Words(read, person_id)
    mine, ours, _ = decisions_for(words)
    agents = await uow.changes.list_by_actor("agent")
    reviewed = await agent_changes_for(uow, person_id, agents, read.items)
    return FirstView(
        needs_you=tuple(needs_you_lines(words)),
        to_decide=tuple(mine),
        ours_to_decide=tuple(ours),
        agent_changes=len(reviewed),
        agent_line=agent_line([w.changes for w in reviewed], agent_runs(agents)),
        captures=await open_captures(uow, person_id),
    )


DATE_LABELS: Final[Mapping[DateKind, str]] = {
    "start": "Start",
    "finish": "Finish",
    "booked": "Booked",
    "started": "Started",
}


def may_set(read: HomeRead, item: Item, status: ItemStatus) -> bool:
    """Whether a write may set the item to ``status`` now: done with nothing open
    under it (``done_refusal``), and a status its parent allows (``parent_refusal``).
    What the pages offer, as the mark, an action, or a status choice."""
    if status == "done" and done_refusal(read.home.descendants(item.id)):
        return False
    parent = read.items.get(item.parent_id) if item.parent_id else None
    return parent_refusal(parent, status) is None


def behind_a_choice(read: HomeRead, item: Item) -> bool:
    """Work under an option not chosen yet (or not chosen), unflagged: its decision's
    page shows it."""
    return not read.views[item.id].flags and any(
        a.type == "option" and a.status != "decided"
        for a in ancestors(item, read.items)
    )


def is_next(read: HomeRead, item: Item) -> bool:
    """Whether a task is one to do next: not blocked, waiting, or on hold, unless a
    flag asks for it."""
    view = read.views[item.id]
    return view.state not in {"blocked", "waiting", "on_hold"} or bool(view.flags)
