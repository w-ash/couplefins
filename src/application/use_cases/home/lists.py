"""The tables of items: Tasks, Projects, and Decisions, each a ``ListSpec`` over one
reader's sheet (``cells.Sheet``).

The views hold what the Home pages hold:

- Tasks. Open: not resolved (open, on hold, or Proposed), and not behind a pending
  choice unless flagged (its decision shows it), except in a decision's own list.
  Mine: open ones the reader is needed by (``needed_by``). Next 14 days: open ones
  whose next date is within 14 days, passed ones included. Waiting on others: open
  ones that wait on a party. By date: open ones in date buckets. Done: done or dropped.
- Projects. Open: open or on hold. Mine: open ones the reader owns. Must: open ones of
  priority Must. On hold. Done.
- Decisions. To decide: open or on hold, and Decided ones that wait on a confirmation.
  Mine to decide: the reader's decisions Needs you lists (``decisions_for``): open
  ones they decide alone, both decide, or either decides, not behind other work, and
  Decided ones that are their move. Decided: Decided or Final. All: not merged.

A list's default order (``order``) is the outline: projects by phase, priority,
underway first, forecast, and title; each one's steps by position under it.
"""

from collections.abc import Callable, Iterable, Sequence
from datetime import date, timedelta
from typing import TYPE_CHECKING, Final
from uuid import UUID

from attrs import evolve

from src.application.use_cases.home.cells import (
    DECIDERS,
    EITHER,
    HEALTH,
    NOBODY,
    PRIORITY_LABELS,
    Sheet,
    changed_cell,
    closed_cell,
    day_cell,
    decide_by_cell,
    decided_cell,
    decides_cell,
    decision_title_cell,
    doer_cell,
    due_cell,
    firm_due_cell,
    health_cell,
    holds_cell,
    next_step_cell,
    open_count,
    owner_cell,
    passed,
    phase_cell,
    pick_cell,
    places_cell,
    priority_cell,
    progress_cell,
    project_cell,
    project_waits_cell,
    status_cell,
    target_cell,
    title_cell,
    waiting_work_cell,
    waits_cell,
)
from src.application.use_cases.home.first_view import (
    NEEDS_YOU_WITHIN,
    behind_a_choice,
    chooser,
    closing,
    count_of,
    decisions_for,
    dotted,
    needed_by,
    party_name,
    progress_of,
)
from src.application.use_cases.home.table import (
    NEUTRAL,
    NONE_VALUE,
    Cell,
    Color,
    Direction,
    Empty,
    Filter,
    Group,
    GroupBy,
    ListSpec,
    Option,
    Row,
    Sort,
    Tone,
    View,
    chart,
    col,
    folded,
    ungrouped,
)
from src.domain.entities.home import (
    BOTH,
    NOT_RECORDED,
    PRIORITIES,
    UNFINISHED_STATUSES,
    Item,
    Phase,
    owner_of,
)
from src.domain.home_status import day_text, tasks_waiting_on

if TYPE_CHECKING:
    from _typeshed import SupportsRichComparison

# Between the two days of a range ("Jan 16 - Feb 28"): an en dash.
DASH: Final = chr(0x2013)
TONE_COLORS: Final[dict[Tone, Color]] = {
    "primary": "primary",
    "warning": "warning",
    "destructive": "destructive",
    "muted": NEUTRAL,
}
_TASK_STATES: Final = (
    "late",
    "waiting",
    "underway",
    "ready",
    "blocked",
    "inactive",
    "on_hold",
    "proposed",
    "done",
    "dropped",
)
_PROJECT_STATES: Final = (
    "underway",
    "not_started",
    "on_hold",
    "proposed",
    "done",
    "dropped",
)
_DECISION_STATES: Final = (
    "late",
    "your_move",
    "open",
    "to_confirm",
    "blocked",
    "on_hold",
    "proposed",
    "decided",
    "final",
    "dropped",
)
_HEALTHS: Final = ("late", "at_risk", "not_known", "on_track")
# States whose group starts folded.
_FOLDED_STATES: Final = frozenset({"done", "dropped", "decided", "final"})
_OPEN_TASK: Final = frozenset({"open", "on_hold", "proposed"})


def key_of(record_id: UUID | None) -> str:
    """An id as a group or filter key; "none" for no record."""
    return str(record_id) if record_id else NONE_VALUE


def rank(order: Sequence[str], value: str) -> int:
    return order.index(value) if value in order else len(order)


def name_key(text: str | None) -> str | None:
    return text.casefold() if text else None


def by(
    key: str,
    label: str,
    value: Callable[[Item], SupportsRichComparison | None],
    direction: Direction = "ascending",
    *,
    only_in_views: bool = False,
) -> Sort[Item]:
    """A sort of items."""
    return Sort(
        key=key,
        label=label,
        direction=direction,
        value=value,
        only_in_views=only_in_views,
    )


def options(
    key: str, label: str, values: Callable[[Item], Iterable[Option]]
) -> Filter[Item]:
    """A filter of items."""
    return Filter(key=key, label=label, values=values)


# -- Groups, sorts, and filters the kinds share ---------------------------------


def phase_words(phase: Phase, today: date) -> str | None:
    """A phase's dates in words ("Jan 16 - Feb 28", "From Jan 16")."""
    start = day_text(phase.starts_on, today) if phase.starts_on else None
    end = day_text(phase.ends_on, today) if phase.ends_on else None
    if start and end:
        return f"{start} {DASH} {end}"
    return f"From {start}" if start else f"To {end}" if end else None


def is_now(phase: Phase, today: date) -> bool:
    """Whether today falls in the phase's dates."""
    if phase.starts_on is None and phase.ends_on is None:
        return False
    return (phase.starts_on or date.min) <= today <= (phase.ends_on or date.max)


def phase_color(s: Sheet, phase_id: UUID | None) -> Color:
    phase = s.phases.get(phase_id) if phase_id else None
    return chart(s.read.phases.index(phase)) if phase else NEUTRAL


def open_projects(s: Sheet) -> list[Item]:
    """The open projects, in order."""
    return sorted(
        (
            i
            for i in s.read.items.values()
            if i.type == "project" and i.status in UNFINISHED_STATUSES
        ),
        key=lambda p: s.order[p.id],
    )


def phase_group(s: Sheet, phase: Phase | None, projects: int, *, adds: bool) -> Group:
    """A phase's group: its dates and how many open projects it has, its color, and
    whether it is now; with ``adds``, an Add row for a project in it."""
    name = phase.name if phase else "No phase"
    return Group(
        key=key_of(phase.id if phase else None),
        label=name,
        color=phase_color(s, phase.id if phase else None),
        meta=dotted(
            phase_words(phase, s.today) if phase else None,
            count_of(projects, "project", "projects") if projects else None,
        )
        or None,
        is_now=phase is not None and is_now(phase, s.today),
        add_label=f"Add a project to {name}" if adds else None,
        add_defaults={"phase_id": str(phase.id) if phase else None} if adds else {},
    )


def phase_groups(s: Sheet, *, adds: bool) -> list[Group]:
    """The phases in order, then No phase."""
    counts: dict[str, int] = {}
    for p in open_projects(s):
        counts[key_of(p.phase_id)] = counts.get(key_of(p.phase_id), 0) + 1
    return [
        phase_group(s, p, counts.get(key_of(p.id if p else None), 0), adds=adds)
        for p in (*s.read.phases, None)
    ]


def phase_group_by(s: Sheet, *, adds: bool = False) -> GroupBy[Item]:
    return GroupBy(
        key="phase",
        label="Phase",
        of=lambda i: key_of(p.id if (p := s.phase(i)) else None),
        groups=lambda _keys: phase_groups(s, adds=adds),
        keep_empty=True,
    )


def late_words(s: Sheet, project: Item) -> str | None:
    late = sum(1 for i in s.live_under(project) if s.read.views[i.id].state == "late")
    return f"{late} late" if late else None


def project_group_by(s: Sheet, what: str, scope: Iterable[Item]) -> GroupBy[Item]:
    """Group by project: every open project of ``scope`` and every project a row is
    in, in order, each with its phase, priority, and late work in words, and an Add
    row for a ``what`` in it."""
    projects = {p.id: p for i in scope if (p := s.project(i)) is not None}

    def groups(keys: set[str]) -> list[Group]:
        shown = [
            p
            for p in projects.values()
            if str(p.id) in keys or p.status in UNFINISHED_STATUSES
        ]
        return [
            Group(
                key=str(p.id),
                label=p.title,
                color=phase_color(s, p.phase_id),
                meta=dotted(
                    phase.name if (phase := s.phase(p)) else None,
                    PRIORITY_LABELS[p.priority] if p.priority else None,
                    late_words(s, p),
                )
                or None,
                add_label=f"Add a {what} to {p.title}",
                add_defaults={"parent_id": str(p.id)},
            )
            for p in sorted(shown, key=lambda p: s.order.get(p.id, 0))
        ]

    return GroupBy(
        key="project",
        label="Project",
        of=lambda i: key_of(p.id if (p := s.project(i)) else None),
        groups=groups,
        keep_empty=True,
    )


def status_key(s: Sheet, item: Item) -> str:
    """The item's state as a group and filter key: a Decided decision is the reader's
    move, or waits on the other's confirmation."""
    state = s.read.views[item.id].state
    if (
        item.type == "decision"
        and state == "decided"
        and item.decided_by != NOT_RECORDED
    ):
        return "to_confirm" if chooser(s.words, item) == s.reader else "your_move"
    return state


def status_group_by(s: Sheet, order: Sequence[str]) -> GroupBy[Item]:
    """Group by state, in ``order``; a settled state's group starts folded."""
    sample: dict[str, Item] = {}

    def of(item: Item) -> str:
        key = status_key(s, item)
        sample.setdefault(key, item)
        return key

    def groups(keys: set[str]) -> list[Group]:
        found: list[Group] = []
        for key in sorted(keys, key=lambda k: rank(order, k)):
            words, tone = s.state_words(sample[key])
            found.append(
                Group(
                    key=key,
                    label=words,
                    color=TONE_COLORS[tone],
                    folded=key in _FOLDED_STATES,
                )
            )
        return found

    return GroupBy(key="status", label="Status", of=of, groups=groups)


def status_sort(s: Sheet, order: Sequence[str]) -> Sort[Item]:
    return by("status", "Status", lambda i: rank(order, status_key(s, i)))


def status_filter(s: Sheet) -> Filter[Item]:
    return options(
        "status",
        "Status",
        lambda i: [Option(status_key(s, i), s.state_words(i)[0])],
    )


def project_filter(s: Sheet) -> Filter[Item]:
    return options(
        "project",
        "Project",
        lambda i: [Option(str(p.id), p.title)] if (p := s.project(i)) else [],
    )


def phase_filter(s: Sheet) -> Filter[Item]:
    def values(i: Item) -> list[Option]:
        phase = s.phase(i)
        if phase is None:
            return [Option(NONE_VALUE, "No phase")]
        return [Option(str(phase.id), phase.name)]

    return options("phase", "Phase", values)


def place_filter(s: Sheet) -> Filter[Item]:
    return options(
        "place",
        "Place",
        lambda i: [Option(str(p.id), p.name) for p in s.places_of.get(i.id, ())],
    )


def party_filter(
    s: Sheet,
    key: str,
    label: str,
    party: Callable[[Item], UUID | None],
    none: str,
) -> Filter[Item]:
    def values(i: Item) -> list[Option]:
        found = s.read.parties.get(pid) if (pid := party(i)) else None
        return [
            Option(str(found.id), found.name) if found else Option(NONE_VALUE, none)
        ]

    return options(key, label, values)


def common_sorts(s: Sheet) -> tuple[Sort[Item], ...]:
    """The sorts every item list has: order, title, last change, and phase."""
    return (
        by("order", "Order", lambda i: s.order.get(i.id)),
        by("title", "Title", lambda i: i.title.casefold()),
        by(
            "changed",
            "Last change",
            lambda i: s.read.home.last_changed.get(i.id),
            "descending",
        ),
        by(
            "phase",
            "Phase",
            lambda i: s.read.phases.index(p) if (p := s.phase(i)) else None,
        ),
    )


def project_sort(s: Sheet) -> Sort[Item]:
    return by(
        "project",
        "Project",
        lambda i: s.order.get(p.id) if (p := s.project(i)) else None,
    )


def item_search(s: Sheet, item: Item) -> str:
    """An item's title, its project's, its places', and the parties it names."""
    project = s.project(item)
    return folded(
        item.title,
        project.title if project and project != item else None,
        *(p.name for p in s.places_of.get(item.id, ())),
        party_name(s.read, item.doer_party_id),
        party_name(s.read, item.waiting_on_party_id),
    )


def searched(noun: str) -> Empty:
    return Empty(
        title=f'No {noun} matches "{{q}}" in {{view}}.',
        hint="Check the words, or clear the search.",
    )


def person_groups(
    s: Sheet, add: Callable[[str], tuple[str, str]] | None = None
) -> list[Group]:
    """A group per person; with ``add``, the Add row's words and the field a new
    record in the group takes the person in."""
    found: list[Group] = []
    for p in sorted(s.read.names, key=s.person_rank.__getitem__):
        words, field = add(s.name(p)) if add else (None, None)
        found.append(
            Group(
                key=str(p),
                label=s.name(p),
                add_label=words,
                add_defaults={field: str(p)} if field else {},
            )
        )
    return found


# -- Tasks ----------------------------------------------------------------------


_TASK_A: Final = (
    col("check", "", "check", 36, 36),
    col("title", "Task", "title", None, 280),
    col("status", "Status", "status", 112, 96),
    col("who", "Who does it", "who", 150, 120, 5),
    col("due", "Due", "date", 92, 80),
    col("waits", "Waits on", "link", 210, 160, 3),
    col("place", "Place", "link", 116, 96, 2),
    col("project", "Project", "link", 150, 120, 4),
    col("phase", "Phase", "link", 110, 96, 1),
    col("owner", "Owner", "who", 150, 120, 6, hidden=True),
    col("firm_due", "Firm due", "date", 92, 80, 7, hidden=True),
    col("changed", "Last change", "date", 104, 92, 8, hidden=True),
)
# By date keeps the project longer than who does it: in a date list, the project is
# the row's context.
_BY_DATE_RANKS: Final = {"phase": 1, "place": 2, "waits": 3, "who": 4, "project": 5}
_TASK_B: Final = tuple(
    evolve(c, drop_rank=_BY_DATE_RANKS.get(c.key, c.drop_rank)) for c in _TASK_A
)
_TASK_C: Final = (
    col("check", "", "check", 36, 36),
    col("title", "Task", "title", None, 280),
    col("status", "Status", "status", 112, 96),
    col("who", "Who does it", "who", 150, 120, 2),
    col("closed", "Done on", "date", 92, 80),
    col("project", "Project", "link", 150, 120, 3),
    col("phase", "Phase", "link", 110, 96, 1),
    col("waits", "Waits on", "link", 210, 160, 4, hidden=True),
    col("place", "Place", "link", 116, 96, 5, hidden=True),
    col("owner", "Owner", "who", 150, 120, 6, hidden=True),
    col("firm_due", "Firm due", "date", 92, 80, 7, hidden=True),
    col("changed", "Last change", "date", 104, 92, 8, hidden=True),
)


def next_day(s: Sheet, item: Item) -> date | None:
    found = s.words.next_date(item)
    return found[1] if found else None


def is_late(s: Sheet, item: Item) -> bool:
    """Late by its state, or by a next date that passed while it is open
    (``passed``)."""
    day = next_day(s, item)
    return s.read.views[item.id].state == "late" or (
        day is not None and passed(s, item, day)
    )


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _month_after(day: date, months: int) -> date:
    """The first day of the month ``months`` after ``day``'s."""
    n = day.year * 12 + day.month - 1 + months
    return date(n // 12, n % 12 + 1, 1)


def date_buckets(today: date) -> list[tuple[str, str, date, date]]:
    """The By date buckets after Late, each with its first and last day: this week
    and next (Monday to Sunday), the rest of next week's month, the two months after
    it, and later."""
    week_end = _monday(today) + timedelta(days=6)
    next_end = week_end + timedelta(days=7)
    months = [_month_after(next_end, n) for n in (1, 2, 3)]
    one_day = timedelta(days=1)
    return [
        ("this_week", "This week", today, week_end),
        ("next_week", "Next week", week_end + one_day, next_end),
        (
            "rest_of_month",
            f"Later in {next_end:%B}",
            next_end + one_day,
            months[0] - one_day,
        ),
        ("month_1", f"{months[0]:%B}", months[0], months[1] - one_day),
        ("month_2", f"{months[1]:%B}", months[1], months[2] - one_day),
        ("later", "Later", months[2], date.max),
    ]


def date_group_by(s: Sheet) -> GroupBy[Item]:
    """Tasks by their next date: Late (late, or a date before today, as a Proposed
    task's may be), the weeks and months ahead, Later, and No date; Later and No date
    start folded."""
    buckets = date_buckets(s.today)

    def of(item: Item) -> str:
        day = next_day(s, item)
        if is_late(s, item) or (day is not None and day < s.today):
            return "late"
        if day is None:
            return "no_date"
        return next(k for k, _, start, end in buckets if start <= day <= end)

    def groups(_keys: set[str]) -> list[Group]:
        return [
            Group(key="late", label="Late", color="destructive"),
            *(
                Group(
                    key=key,
                    label=label,
                    meta=(
                        f"{day_text(start, s.today)} {DASH} {day_text(end, s.today)}"
                        if end != date.max
                        else None
                    ),
                    folded=key == "later",
                )
                for key, label, start, end in buckets
            ),
            Group(key="no_date", label="No date", folded=True),
        ]

    return GroupBy(key="date", label="Date", of=of, groups=groups, only_in_views=True)


def party_groups(
    s: Sheet, *, adds: bool, color: Color, none: str
) -> Callable[[set[str]], list[Group]]:
    """A group per party a row names, by name, then ``none``: with ``adds``, an Add
    row for a task the party does. The meta is a party's trade."""

    def groups(keys: set[str]) -> list[Group]:
        parties = sorted(
            (s.read.parties[UUID(k)] for k in keys if k != NONE_VALUE),
            key=lambda p: p.name.casefold(),
        )
        return [
            *(
                Group(
                    key=str(p.id),
                    label=p.name,
                    color=color,
                    meta=p.trade,
                    add_label=f"Add a task for {p.name}" if adds else None,
                    add_defaults={"doer_party_id": str(p.id)} if adds else {},
                )
                for p in parties
            ),
            Group(key=NONE_VALUE, label=none),
        ]

    return groups


def waits_groups(
    s: Sheet, records: Sequence[Item]
) -> Callable[[set[str]], list[Group]]:
    """A group per party waited on, with its trade and the first ask."""
    plain = party_groups(s, adds=False, color="warning", none="Waits on no one")

    def groups(keys: set[str]) -> list[Group]:
        first: dict[str, date] = {}
        for i in records:
            if i.waiting_on_party_id and i.asked_on:
                k = str(i.waiting_on_party_id)
                first[k] = min(first.get(k, date.max), i.asked_on)
        return [
            evolve(
                g,
                meta=dotted(
                    g.meta,
                    f"asked {day_text(first[g.key], s.today)}"
                    if g.key in first
                    else None,
                )
                or None,
            )
            for g in plain(keys)
        ]

    return groups


def _dates_values(s: Sheet, item: Item) -> list[Option]:
    found = [Option("firm_due", "Has a firm due")] if item.firm_due else []
    if is_late(s, item):
        found.append(Option("late", "Late"))
    if next_day(s, item) is None:
        found.append(Option("no_date", "No date"))
    return found


def task_row(s: Sheet, item: Item, group: str) -> Row:
    return s.row(
        item,
        group,
        {
            "check": Cell(value=item.status),
            "title": title_cell(s, item),
            "status": status_cell(s, item),
            "who": doer_cell(s, item),
            "due": due_cell(s, item),
            "waits": waits_cell(s, item),
            "place": places_cell(s, item),
            "project": project_cell(s, item),
            "phase": phase_cell(s.phase(item)),
            "owner": owner_cell(s, item),
            "firm_due": firm_due_cell(s, item),
            "changed": changed_cell(s, item),
            "closed": closed_cell(s, item),
        },
    )


def task_spec(
    s: Sheet, scope: Sequence[Item], *, in_decision: bool = False
) -> ListSpec[Item]:
    """Tasks, over ``scope``: the tasks of a project, party, place, or decision, or
    every task. In a decision's list, work behind its choice is open work."""
    read, reader = s.read, s.reader
    name = s.name(reader)
    soon = s.today + NEEDS_YOU_WITHIN

    def is_open(i: Item) -> bool:
        return i.status in _OPEN_TASK and (in_decision or not behind_a_choice(read, i))

    def is_soon(i: Item) -> bool:
        day = next_day(s, i)
        return is_open(i) and day is not None and day <= soon

    sorts = (
        *common_sorts(s),
        project_sort(s),
        by("due", "Due", lambda i: next_day(s, i)),
        by(
            "asked",
            "Asked",
            lambda i: (not read.views[i.id].flags, i.asked_on) if i.asked_on else None,
        ),
        status_sort(s, _TASK_STATES),
        by("who", "Who does it", lambda i: name_key(party_name(read, i.doer_party_id))),
        by(
            "owner",
            "Owner",
            lambda i: (
                name_key(read.names.get(o)) if (o := owner_of(i, read.items)) else None
            ),
        ),
        by("firm_due", "Firm due", lambda i: i.firm_due),
        by(
            "closed",
            "Done on",
            lambda i: c.at if (c := closing(s.words, i)) else None,
            "descending",
            only_in_views=True,
        ),
    )
    views: tuple[View[Item], ...] = (
        View(
            key="open",
            label="Open",
            holds=is_open,
            sort="order",
            group="project",
            columns=_TASK_A,
            empty=Empty(
                title="No open tasks.",
                hint="Add a task to a project, or file a capture as one.",
            ),
        ),
        View(
            key="mine",
            label="Mine",
            holds=lambda i: is_open(i) and reader in needed_by(read, i),
            sort="order",
            group="project",
            columns=_TASK_A,
            empty=Empty(
                title=f"Nothing for {name} to do.",
                hint=f"Tasks {name} does, or that sit in {name}'s projects, show here.",
            ),
        ),
        View(
            key="soon",
            label="Next 14 days",
            holds=is_soon,
            sort="due",
            group="project",
            columns=_TASK_A,
            empty=Empty(
                title="Nothing is due in the next 14 days.",
                hint=f"Open tasks with a date before {day_text(soon, s.today)} show "
                "here. See By date for later work.",
            ),
        ),
        View(
            key="waiting",
            label="Waiting on others",
            holds=lambda i: is_open(i) and i.waiting_on_party_id is not None,
            sort="asked",
            group="waits",
            columns=_TASK_A,
            empty=Empty(
                title="We wait on no one.",
                hint="A task shows here once it waits on a firm or a person, with the "
                "day you asked.",
            ),
        ),
        View(
            key="by_date",
            label="By date",
            holds=is_open,
            sort="due",
            group="date",
            columns=_TASK_B,
            empty=Empty(
                title="No open tasks.",
                hint="Add a task, then give it a date to see it here.",
            ),
            sorts=("due",),
            groups=("date",),
        ),
        View(
            key="done",
            label="Done",
            holds=lambda i: i.status in {"done", "dropped"},
            sort="closed",
            group="none",
            columns=_TASK_C,
            empty=Empty(
                title="No task is done yet.",
                hint="Mark a task done with its circle, and it moves here.",
            ),
            sorts=tuple(x.key for x in sorts),
        ),
    )
    return ListSpec(
        kind="tasks",
        views=views,
        sorts=sorts,
        group_bys=(
            project_group_by(s, "task", scope),
            phase_group_by(s),
            status_group_by(s, _TASK_STATES),
            GroupBy(
                key="who",
                label="Who does it",
                of=lambda i: key_of(i.doer_party_id),
                groups=party_groups(s, adds=True, color=NEUTRAL, none=NOBODY),
            ),
            GroupBy(
                key="waits",
                label="Waits on",
                of=lambda i: key_of(i.waiting_on_party_id),
                groups=waits_groups(s, scope),
            ),
            ungrouped("Tasks", "Add a task"),
            date_group_by(s),
        ),
        filters=(
            status_filter(s),
            party_filter(s, "who", "Who does it", lambda i: i.doer_party_id, NOBODY),
            project_filter(s),
            phase_filter(s),
            place_filter(s),
            party_filter(
                s,
                "waits",
                "Waits on",
                lambda i: i.waiting_on_party_id,
                "Waits on no one",
            ),
            options("dates", "Dates", lambda i: _dates_values(s, i)),
        ),
        row=lambda i, g: task_row(s, i, g),
        search=lambda i: item_search(s, i),
        searched=searched("task"),
    )


# -- Projects -------------------------------------------------------------------


PROJECT_COLUMNS: Final = (
    col("title", "Project", "title", None, 280),
    col("status", "Status", "status", 112, 96),
    col("health", "Health", "status", 104, 96, 3),
    col("owner", "Owner", "who", 150, 120),
    col("target", "Target", "date", 92, 80),
    col("waits", "Waits on", "link", 210, 160, 2),
    col("place", "Place", "link", 116, 96, 1),
    col("priority", "Priority", "text", 96, 80, 4),
    col("phase", "Phase", "link", 110, 96, 5),
    col("progress", "Progress", "progress", 116, 104),
    col("next", "Next", "link", 210, 160, 6, hidden=True),
    col("forecast", "Forecast", "date", 92, 80, 7, hidden=True),
)
_PROJECT_B: Final = (
    col("title", "Project", "title", None, 280),
    col("status", "Status", "status", 112, 96),
    col("owner", "Owner", "who", 150, 120),
    col("closed", "Closed", "date", 92, 80),
    col("holds", "Holds", "text", 200, 120, 2),
    col("phase", "Phase", "link", 110, 96, 1),
)


def project_row(s: Sheet, project: Item, group: str) -> Row:
    """A project's row: every cell a table, an outline, or a board card draws."""
    open_tasks = open_count(s, project)
    return s.row(
        project,
        group,
        {
            "title": title_cell(
                s, project, f"{open_tasks} open" if open_tasks else None
            ),
            "status": status_cell(s, project),
            "health": health_cell(s, project),
            "owner": owner_cell(s, project),
            "target": target_cell(s, project),
            "waits": project_waits_cell(s, project),
            "place": places_cell(s, project),
            "priority": priority_cell(project),
            "phase": phase_cell(s.phase(project), editable=True),
            "progress": progress_cell(s, project),
            "next": next_step_cell(s, project),
            "forecast": day_cell(s.read.views[project.id].forecast, s.today),
            "closed": closed_cell(s, project),
            "holds": holds_cell(s, project),
        },
    )


def priority_groups(phase: Phase | None = None, *, nested: bool = False) -> list[Group]:
    """Must, Should, Could, Won't, and No priority, each with an Add row for a project
    of it. ``nested`` puts them under a phase's group (``phase``, or No phase), whose
    key heads each of theirs."""
    parent = key_of(phase.id if phase else None) if nested else None
    found: list[Group] = []
    for priority in (*PRIORITIES, None):
        label = PRIORITY_LABELS[priority] if priority else "No priority"
        defaults: dict[str, str | None] = {"priority": priority}
        if nested:
            defaults["phase_id"] = str(phase.id) if phase else None
        key = priority or NONE_VALUE
        found.append(
            Group(
                key=f"{parent}/{key}" if parent else key,
                label=label,
                parent_key=parent,
                add_label=f"Add a {label} project" if priority else "Add a project",
                add_defaults=defaults,
            )
        )
    return found


def project_spec(s: Sheet) -> ListSpec[Item]:
    """Projects."""
    read, reader = s.read, s.reader
    views_of = read.views
    name = s.name(reader)

    def is_open(p: Item) -> bool:
        return p.status in UNFINISHED_STATUSES

    def percent(p: Item) -> float | None:
        done, total = progress_of(read, p)
        return done / total if total else None

    sorts = (
        *common_sorts(s),
        by("target", "Target", lambda p: p.target),
        by("progress", "Progress", percent, "descending"),
        by(
            "health",
            "Health",
            lambda p: rank(_HEALTHS, h) if (h := views_of[p.id].health) else None,
        ),
        status_sort(s, _PROJECT_STATES),
        by(
            "owner",
            "Owner",
            lambda p: name_key(read.names.get(o)) if (o := p.owner_person_id) else None,
        ),
        by(
            "priority",
            "Priority",
            lambda p: PRIORITIES.index(p.priority) if p.priority else None,
        ),
        by("forecast", "Forecast", lambda p: views_of[p.id].forecast),
        by(
            "closed",
            "Closed",
            lambda p: c.at if (c := closing(s.words, p)) else None,
            "descending",
            only_in_views=True,
        ),
    )

    def view(
        key: str, label: str, holds: Callable[[Item], bool], empty: Empty
    ) -> View[Item]:
        return View(
            key=key,
            label=label,
            holds=holds,
            sort="order",
            group="phase",
            columns=PROJECT_COLUMNS,
            empty=empty,
        )

    views: tuple[View[Item], ...] = (
        view(
            "open",
            "Open",
            is_open,
            Empty(
                title="No open projects.", hint="Add a project, then put it in a phase."
            ),
        ),
        view(
            "mine",
            "Mine",
            lambda p: is_open(p) and p.owner_person_id == reader,
            Empty(
                title=f"{name} owns no open project.",
                hint=f"Projects {name} owns show here.",
            ),
        ),
        view(
            "must",
            "Must",
            lambda p: is_open(p) and p.priority == "must",
            Empty(
                title="No open project is a Must.",
                hint="Give a project the priority Must in its panel.",
            ),
        ),
        view(
            "on_hold",
            "On hold",
            lambda p: p.status == "on_hold",
            Empty(title="No project is on hold."),
        ),
        View(
            key="done",
            label="Done",
            holds=lambda p: p.status == "done",
            sort="closed",
            group="none",
            columns=_PROJECT_B,
            empty=Empty(
                title="No project is done yet.",
                hint="A project is done once nothing under it is open.",
            ),
            sorts=tuple(x.key for x in sorts),
        ),
    )
    return ListSpec(
        kind="projects",
        views=views,
        sorts=sorts,
        group_bys=(
            phase_group_by(s, adds=True),
            GroupBy(
                key="priority",
                label="Priority",
                of=lambda p: p.priority or NONE_VALUE,
                groups=lambda _keys: priority_groups(),
                keep_empty=True,
            ),
            status_group_by(s, _PROJECT_STATES),
            GroupBy(
                key="owner",
                label="Owner",
                of=lambda p: key_of(p.owner_person_id),
                groups=lambda _keys: [
                    *person_groups(
                        s, lambda who: (f"Add a project for {who}", "owner_person_id")
                    ),
                    Group(key=NONE_VALUE, label="No owner"),
                ],
            ),
            GroupBy(
                key="health",
                label="Health",
                of=lambda p: views_of[p.id].health or NONE_VALUE,
                groups=lambda _keys: [
                    *(
                        Group(
                            key=h, label=HEALTH[h][0], color=TONE_COLORS[HEALTH[h][1]]
                        )
                        for h in _HEALTHS
                    ),
                    Group(key=NONE_VALUE, label="Closed"),
                ],
            ),
            ungrouped("Projects", "Add a project"),
        ),
        filters=(
            status_filter(s),
            options(
                "health",
                "Health",
                lambda p: (
                    [Option(h, HEALTH[h][0])] if (h := views_of[p.id].health) else []
                ),
            ),
            options(
                "owner",
                "Owner",
                lambda p: [
                    Option(str(o), s.name(o))
                    if (o := p.owner_person_id)
                    else Option(NONE_VALUE, "No owner")
                ],
            ),
            options(
                "priority",
                "Priority",
                lambda p: [
                    Option(p.priority, PRIORITY_LABELS[p.priority])
                    if p.priority
                    else Option(NONE_VALUE, "No priority")
                ],
            ),
            phase_filter(s),
        ),
        row=lambda p, g: project_row(s, p, g),
        search=lambda p: item_search(s, p),
        searched=searched("project"),
    )


# -- Decisions ------------------------------------------------------------------


_DECISION_A: Final = (
    col("check", "", "check", 36, 36),
    col("title", "Decision", "title", None, 280),
    col("status", "Status", "status", 112, 96),
    col("who", "Who decides", "who", 150, 120),
    col("due", "Decide by", "date", 92, 80),
    col("waiting_work", "Tasks waiting", "count", 104, 88, align="end"),
    col("waits", "Waits on", "link", 210, 160, 3),
    col("place", "Place", "link", 116, 96, 2),
    col("project", "Project", "link", 150, 120, 4),
    col("phase", "Phase", "link", 110, 96, 1),
    col("pick", "Pick", "text", 96, 80, 5, hidden=True),
)
_DECISION_B: Final = (
    col("check", "", "check", 36, 36),
    col("title", "Decision", "title", None, 280),
    col("status", "Status", "status", 112, 96),
    col("decided", "Decided", "text", 220, 160),
    col("place", "Place", "link", 116, 96, 2),
    col("project", "Project", "link", 150, 120, 3),
    col("phase", "Phase", "link", 110, 96, 1),
)
_SETTLED: Final = frozenset({"decided", "final"})


def decision_row(s: Sheet, decision: Item, group: str) -> Row:
    return s.row(
        decision,
        group,
        {
            "check": Cell(value=decision.status),
            "title": decision_title_cell(s, decision),
            "status": status_cell(s, decision),
            "who": decides_cell(s, decision),
            "due": decide_by_cell(s, decision),
            "waiting_work": waiting_work_cell(s, decision),
            "waits": waits_cell(s, decision),
            "place": places_cell(s, decision),
            "project": project_cell(s, decision),
            "phase": phase_cell(s.phase(decision)),
            "pick": pick_cell(decision),
            "decided": decided_cell(s, decision),
        },
    )


def decider_key(decision: Item) -> str:
    """Who decides, as a group and filter key: a person's id, both, or either."""
    rule = decision.decided_by
    return EITHER if rule is None or rule == NOT_RECORDED else rule


def waits_confirmation(decision: Item) -> bool:
    """A Decided decision with a decider waits on a confirmation (Final)."""
    return decision.status == "decided" and decision.decided_by != NOT_RECORDED


def decision_spec(s: Sheet, scope: Sequence[Item]) -> ListSpec[Item]:
    """Decisions, over ``scope``: a project's decisions, or every decision."""
    read = s.read
    name = s.name(s.reader)
    # The reader's decisions to make now, as Needs you lists them.
    alone, shared, _ = decisions_for(s.words)
    mine = {line.item.id for line in (*alone, *shared)}

    def who_label(key: str) -> str:
        return DECIDERS.get(key) or s.name(UUID(key))

    sorts = (
        *common_sorts(s),
        project_sort(s),
        by("due", "Decide by", lambda d: read.views[d.id].decide_by),
        by(
            "waiting_work",
            "Tasks waiting",
            lambda d: tasks_waiting_on(read.home, d.id),
            "descending",
        ),
        status_sort(s, _DECISION_STATES),
        by("who", "Who decides", lambda d: who_label(decider_key(d)).casefold()),
        by(
            "decided",
            "Decided",
            lambda d: x.at if (x := read.settled.get(d.id)) else None,
            "descending",
            only_in_views=True,
        ),
    )
    views: tuple[View[Item], ...] = (
        View(
            key="to_decide",
            label="To decide",
            holds=lambda d: d.status in UNFINISHED_STATUSES or waits_confirmation(d),
            sort="order",
            group="project",
            columns=_DECISION_A,
            empty=Empty(
                title="Nothing is left to decide.",
                hint="Add a decision to a project when a question comes up.",
            ),
        ),
        View(
            key="mine",
            label="Mine to decide",
            holds=lambda d: d.id in mine,
            sort="order",
            group="project",
            columns=_DECISION_A,
            empty=Empty(
                title=f"Nothing for {name} to decide.",
                hint=f"Decisions {name} decides, or both of you decide, show here.",
            ),
        ),
        View(
            key="decided",
            label="Decided",
            holds=lambda d: d.status in _SETTLED,
            sort="decided",
            group="none",
            columns=_DECISION_B,
            empty=Empty(
                title="No decision is made yet.",
                hint="Record a choice in a decision's panel, and it moves here.",
            ),
            sorts=tuple(x.key for x in sorts),
        ),
        View(
            key="all",
            label="All",
            holds=lambda _d: True,
            sort="order",
            group="status",
            columns=_DECISION_A,
            empty=Empty(title="No decisions yet.", hint="Add a decision to a project."),
        ),
    )

    def who_groups(_keys: set[str]) -> list[Group]:
        return [
            *person_groups(s, lambda who: (f"Add a decision for {who}", "decided_by")),
            *(
                Group(
                    key=key,
                    label=label,
                    add_label=f"Add a decision for {label.lower()}",
                    add_defaults={"decided_by": BOTH if key == BOTH else None},
                )
                for key, label in DECIDERS.items()
            ),
        ]

    return ListSpec(
        kind="decisions",
        views=views,
        sorts=sorts,
        group_bys=(
            project_group_by(s, "decision", scope),
            phase_group_by(s),
            status_group_by(s, _DECISION_STATES),
            GroupBy(key="who", label="Who decides", of=decider_key, groups=who_groups),
            ungrouped("Decisions", "Add a decision"),
        ),
        filters=(
            status_filter(s),
            options(
                "who",
                "Who decides",
                lambda d: [Option(decider_key(d), who_label(decider_key(d)))],
            ),
            project_filter(s),
            phase_filter(s),
            place_filter(s),
        ),
        row=lambda d, g: decision_row(s, d, g),
        search=lambda d: item_search(s, d),
        searched=searched("decision"),
    )
