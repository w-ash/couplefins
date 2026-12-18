"""The Home reads each page makes: a list of one kind, the phases outline, Needs you,
the menu's counts, the Dashboard's summary, and the pickers' choices.

Needs you is four sections of one table, by the first view's rules: To do (the tasks
that need the reader now, then proposals to answer), To decide (the reader's
decisions, theirs alone first, then shared ones; blocked ones are counted, not
listed), Captures to file (both people's, the reader's first), and Agent changes (the
reader's agent writes of the last ``RECENT`` days: folded runs, newest first, then
single writes, five rows in all).

The menu counts what each page's first view holds: Needs you its To do and To decide,
Projects and Tasks their Open view, Decisions Mine to decide, Captures To file, and
Agent changes the reader's agent writes of the last ``RECENT`` days. Needs you,
Decisions, Captures, and Agent changes ask for attention while they hold any.
"""

from collections.abc import Sequence
from datetime import timedelta
from typing import Final
from uuid import UUID

from attrs import define, evolve

from src.application.use_cases._shared.home_writes import CAPTURE
from src.application.use_cases.home.cells import (
    PRIORITY_LABELS,
    Sheet,
    decides_cell,
    doer_cell,
    due_cell,
    initials,
    owner_cell,
    project_cell,
    status_cell,
    title_cell,
)
from src.application.use_cases.home.first_view import (
    Line,
    Words,
    count_of,
    decision_details,
    decisions_for,
    dotted,
    imported_line,
    needs_you_lines,
    next_date_for,
    one_line,
    progress_of,
    run_line,
    who_chose,
)
from src.application.use_cases.home.history import read_words, review_words
from src.application.use_cases.home.lists import (
    PROJECT_COLUMNS,
    decision_spec,
    key_of,
    phase_color,
    phase_group,
    priority_groups,
    project_row,
    project_spec,
    task_spec,
)
from src.application.use_cases.home.reads import HomeRead, read_home
from src.application.use_cases.home.record_lists import (
    Handled,
    capture_spec,
    party_spec,
    party_work,
    place_spec,
    place_work,
)
from src.application.use_cases.home.review import (
    AGENT,
    entry_of,
    review_list,
    undo_cell,
)
from src.application.use_cases.home.table import (
    NONE_VALUE,
    Action,
    Avatar,
    Cell,
    Color,
    Column,
    Empty,
    Group,
    Link,
    ListKind,
    ListParams,
    ListRead,
    More,
    Row,
    col,
    folded,
    progress,
    run_list,
)
from src.application.use_cases.home.undo import (
    agent_write,
    handling,
    reviewed_writes,
)
from src.application.use_cases.home.undo_records import RecordsNow
from src.domain.entities.home import (
    PRIORITIES,
    UNFINISHED_STATUSES,
    Capture,
    Change,
    Item,
    ItemType,
    Party,
    format_ref,
)
from src.domain.exceptions import NotFoundError, ValidationError
from src.domain.home_runs import agent_runs, folded_runs
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol

# How far back the agent changes Needs you and the menu count reach.
RECENT: Final = timedelta(days=7)
# The rows the Agent changes section shows, and the folded runs among them.
_AGENT_ROWS: Final = 5
_RUN_ROWS: Final = 3


@define(frozen=True, slots=True, kw_only=True)
class Scope:
    """What a list is the work of: a project, party, place, or decision (tasks), or a
    phase (projects)."""

    project: UUID | None = None
    party: UUID | None = None
    place: UUID | None = None
    decision: UUID | None = None
    phase: UUID | None = None


def _item_of(read: HomeRead, item_id: UUID, kind: str) -> Item:
    item = read.items.get(item_id)
    if item is None or item.type != kind:
        raise NotFoundError(f"No such {kind}")
    return item


def _in_order(s: Sheet, items: Sequence[Item]) -> list[Item]:
    return sorted(items, key=lambda i: s.order.get(i.id, len(s.order)))


def _tasks(s: Sheet, scope: Scope) -> list[Item]:
    """The tasks of the scope, in order."""
    read = s.read
    tasks = [
        i for i in read.items.values() if i.type == "task" and i.status != "merged"
    ]
    if scope.project is not None:
        under = {
            i.id
            for i in read.home.descendants(_item_of(read, scope.project, "project").id)
        }
        tasks = [t for t in tasks if t.id in under]
    if scope.decision is not None:
        under = {
            i.id
            for i in read.home.descendants(
                _item_of(read, scope.decision, "decision").id
            )
        }
        tasks = [t for t in tasks if t.id in under]
    if scope.party is not None:
        if scope.party not in read.parties:
            raise NotFoundError("No such party")
        tasks = [
            t for t in tasks if scope.party in {t.doer_party_id, t.waiting_on_party_id}
        ]
    if scope.place is not None:
        if scope.place not in read.places:
            raise NotFoundError("No such place")
        tasks = [
            t
            for t in tasks
            if any(_inside(s, p.id, scope.place) for p in s.places_of.get(t.id, ()))
        ]
    return _in_order(s, tasks)


def _inside(s: Sheet, place_id: UUID, within: UUID) -> bool:
    """Whether a place is ``within``, or inside it."""
    seen: set[UUID] = set()
    node = s.read.places.get(place_id)
    while node is not None and node.id not in seen:
        if node.id == within:
            return True
        seen.add(node.id)
        node = s.read.places.get(node.part_of_id) if node.part_of_id else None
    return False


def _check_scope(kind: ListKind, scope: Scope) -> None:
    allowed = {
        "tasks": {"project", "party", "place", "decision"},
        "projects": {"phase"},
    }
    given = {
        k
        for k in ("project", "party", "place", "decision", "phase")
        if getattr(scope, k)
    }
    if given - allowed.get(kind, set()):
        raise ValidationError(f"The {kind} list takes no {', '.join(sorted(given))}")


async def _handled(uow: UnitOfWorkProtocol) -> list[Handled]:
    """Every capture, with the change that filed or dismissed it."""
    captures = await uow.captures.list_all()
    closed = [c.id for c in captures if not c.is_open]
    changes: dict[UUID, list[Change]] = {}
    for c in await uow.changes.list_for_records(closed):
        if c.record_kind == CAPTURE:
            changes.setdefault(c.record_id, []).append(c)
    return [Handled(c, handling(changes.get(c.id, ()))) for c in captures]


def _of_type(s: Sheet, kind: str) -> list[Item]:
    """The items of a type, merged ones left out, in order."""
    return _in_order(
        s, [i for i in s.read.items.values() if i.type == kind and i.status != "merged"]
    )


def _list(s: Sheet, kind: ListKind, scope: Scope, params: ListParams) -> ListRead:
    """A list of items, parties, or places."""
    match kind:
        case "tasks":
            tasks = _tasks(s, scope)
            spec = task_spec(s, tasks, in_decision=scope.decision is not None)
            return run_list(spec, tasks, params)
        case "projects":
            if scope.phase is not None and scope.phase not in s.phases:
                raise NotFoundError("No such phase")
            projects = [
                p
                for p in _of_type(s, "project")
                if scope.phase is None or p.phase_id == scope.phase
            ]
            return run_list(project_spec(s), projects, params)
        case "decisions":
            decisions = _of_type(s, "decision")
            return run_list(decision_spec(s, decisions), decisions, params)
        case "parties":
            return run_list(party_spec(s), party_work(s), params)
        case _:
            works = place_work(s)
            return run_list(place_spec(s, works), works, params)


async def home_list(
    uow: UnitOfWorkProtocol,
    reader: UUID,
    kind: ListKind,
    params: ListParams,
    scope: Scope | None = None,
) -> ListRead:
    """One page of a Home list for the reader (``table.run_list``)."""
    scope = scope or Scope()
    _check_scope(kind, scope)
    if kind == "review":
        return await review_list(uow, reader, params)
    s = Sheet(await read_home(uow), reader)
    if kind == "captures":
        return run_list(capture_spec(s), await _handled(uow), params)
    return _list(s, kind, scope, params)


# -- The phases outline -----------------------------------------------------------


@define(frozen=True, slots=True, kw_only=True)
class Outline:
    """The open projects by phase, then priority: the phases and their priorities as
    nested groups (``Group.parent_key``), and each project a row in its leaf group."""

    columns: tuple[Column, ...]
    groups: tuple[Group, ...]
    rows: tuple[Row, ...]
    empty: Empty


async def home_outline(uow: UnitOfWorkProtocol, reader: UUID) -> Outline:
    s = Sheet(await read_home(uow), reader)
    read = s.read
    projects = _in_order(
        s,
        [
            i
            for i in read.items.values()
            if i.type == "project" and i.status in UNFINISHED_STATUSES
        ],
    )
    phases = [*read.phases, None]
    groups: list[Group] = []
    rows: list[Row] = []
    for phase in phases:
        key = key_of(phase.id if phase else None)
        mine = [p for p in projects if key_of(p.phase_id) == key]
        bars = [progress_of(read, p) for p in mine]
        done, total = sum(b[0] for b in bars), sum(b[1] for b in bars)
        nested = priority_groups(phase, nested=True)
        counts: dict[str, int] = {}
        for p in mine:
            leaf = f"{key}/{p.priority or NONE_VALUE}"
            counts[leaf] = counts.get(leaf, 0) + 1
            rows.append(project_row(s, p, leaf))
        groups.append(
            evolve(
                phase_group(s, phase, len(mine), adds=True),
                count=len(mine),
                progress=progress(
                    done, total, f"{done} of {count_of(total, 'task', 'tasks')} done"
                )
                if total
                else None,
            )
        )
        groups.extend(evolve(g, count=counts.get(g.key, 0)) for g in nested)
    order = {g.key: n for n, g in enumerate(groups)}
    return Outline(
        columns=PROJECT_COLUMNS,
        groups=tuple(groups),
        rows=tuple(sorted(rows, key=lambda r: order[r.group_key])),
        empty=Empty(
            title="No open projects.", hint="Add a project, then put it in a phase."
        ),
    )


# -- Needs you ----------------------------------------------------------------------


_NEEDS_COLUMNS: Final = (
    col("check", "", "check", 36, 36),
    col("title", "What", "title", None, 280),
    col("status", "Status", "status", 112, 96, 3),
    col("who", "Who", "who", 150, 120, 2),
    col("when", "When", "date", 92, 80),
    col("why", "Why now", "text", 240, 160),
    col("project", "Project", "link", 150, 120, 1),
    col("actions", "", "actions", 136, 136, align="end"),
)


@define(frozen=True, slots=True, kw_only=True)
class Section:
    key: str
    title: str
    count: int
    rows: tuple[Row, ...]
    color: Color
    meta: str | None = None
    more: More | None = None


@define(frozen=True, slots=True, kw_only=True)
class NeedsYou:
    lead: str
    imported: str | None
    q: str | None
    columns: tuple[Column, ...]
    sections: tuple[Section, ...]
    empty: Empty


def _who(s: Sheet, item: Item) -> Cell:
    if item.type == "task":
        return doer_cell(s, item)
    return decides_cell(s, item) if item.type == "decision" else owner_cell(s, item)


def _line_row(s: Sheet, line: Line, group: str, why: str | None) -> Row:
    item = line.item
    answer = (
        (
            Action(key="yes", label="Yes", target_id=item.id, primary=True),
            Action(key="no", label="No", target_id=item.id),
        )
        if line.can_answer
        else ()
    )
    return s.row(
        item,
        group,
        {
            "check": Cell(value=item.status),
            "title": title_cell(s, item),
            "status": status_cell(s, item),
            "who": _who(s, item),
            "when": due_cell(s, item) if item.type == "task" else Cell(),
            "why": Cell(text=why, title=why),
            "project": project_cell(s, item) if item.type != "project" else Cell(),
            "actions": Cell(actions=answer),
        },
        completes=line.can_mark_done,
    )


def _to_do_why(s: Sheet, line: Line) -> str | None:
    """Why a task needs the reader now: its flag, what it comes after, its ask, or
    its date; a proposal waits for a yes or no."""
    if line.can_answer:
        return "Say yes or no"
    return line.flag or line.waits or line.asked or s.words.dated(line.item)


def _decide_why(s: Sheet, decision: Item) -> str | None:
    """What a decision to make says: who chose what, when it is the reader's move,
    then its decide-by and the tasks that wait on it."""
    said = who_chose(s.words, decision) if decision.status == "decided" else None
    return dotted(said, *decision_details(s.words, decision)) or None


def _capture_row(s: Sheet, capture: Capture) -> Row:
    at = capture.captured_at
    return Row(
        id=capture.id,
        type="capture",
        group_key="captures_to_file",
        cells={
            "title": Cell(
                text=one_line(capture.text), value=capture.text, title=capture.text
            ),
            "who": Cell(
                text=s.name(capture.person_id),
                value=str(capture.person_id),
                avatar=s.person_avatar(capture.person_id),
            ),
            "when": Cell(text=s.day(at), value=at.isoformat()),
            "why": Cell(text="From the daily notice"),
            "actions": Cell(
                actions=(
                    Action(
                        key="file", label="File", target_id=capture.id, primary=True
                    ),
                )
            ),
        },
        meta=s.day(at),
    )


async def recent_agent_writes(
    uow: UnitOfWorkProtocol, read: HomeRead, reader: UUID
) -> tuple[list[tuple[Change, ...]], list[Change]]:
    """The reader's agent writes of the last ``RECENT`` days, newest first, and every
    agent change of those days."""
    since = await uow.changes.list_since(read.now - RECENT, actor_kind=AGENT)
    agents = since[::-1]
    return reviewed_writes(reader, agents, read.items), agents


async def _agent_section(uow: UnitOfWorkProtocol, s: Sheet) -> Section:
    """The folded runs, newest first, then single writes, five rows in all."""
    read = s.read
    writes, agents = await recent_agent_writes(uow, read, s.reader)
    runs = folded_runs(writes, agent_runs(agents))
    in_runs = {cid for r in runs for cid in r.change_ids}
    rows: list[Row] = []
    for run in runs[:_RUN_ROWS]:
        first = run.writes[0][0]
        token = first.token_name or "An agent"
        rows.append(
            Row(
                id=first.id,
                type="run",
                group_key="agent_changes",
                cells={
                    "title": Cell(text=run.why or token, title=run.why),
                    "who": Cell(text=token, avatar=Avatar(initials(token), "agent")),
                    "when": Cell(text=s.day(run.at), value=run.at.isoformat()),
                    "why": Cell(
                        text=count_of(len(run.writes), "change", "changes")
                        + f" by {token}"
                    ),
                    "actions": Cell(
                        actions=(
                            Action(
                                key="look",
                                label="Look",
                                link=Link("review", first.id),
                                group=f"run:{run.key.token_name}:{run.key.start.isoformat()}",
                            ),
                        )
                    ),
                },
                meta=run_line(run),
            )
        )
    words = read_words(read)
    now = RecordsNow.of_read(uow, read)
    for write in [w for w in writes if w[0].id not in in_runs][
        : _AGENT_ROWS - len(rows)
    ]:
        first = write[0]
        said = review_words(words, await agent_write(uow, write, read.items, now))
        item = read.items.get(first.record_id)
        token = first.token_name or "An agent"
        rows.append(
            Row(
                id=first.id,
                type="change",
                link=s.link(item) if item else None,
                group_key="agent_changes",
                cells={
                    "title": Cell(
                        text=words.names.get(str(first.record_id)),
                        link=s.link(item) if item else None,
                    ),
                    "who": Cell(
                        text=said.author, avatar=Avatar(initials(token), "agent")
                    ),
                    "when": Cell(text=s.day(first.at), value=first.at.isoformat()),
                    "why": Cell(text=said.words, title=said.words),
                    "project": project_cell(s, item) if item else Cell(),
                    "actions": undo_cell(
                        words,
                        entry_of(s.reader, words, read.items, write),
                        said,
                        read.items,
                    ),
                },
                meta=said.words,
            )
        )
    return Section(
        key="agent_changes",
        title="Agent changes",
        count=len(writes),
        rows=tuple(rows),
        color="neutral",
        more=More(label=f"All {len(writes)} on Agent changes", list="review")
        if len(writes) > len(rows)
        else None,
    )


def _searched(section: Section, q: str) -> Section:
    """The section's rows whose words hold the search, and their count."""
    if not q:
        return section
    rows = tuple(
        r
        for r in section.rows
        if folded(q) in folded(*(c.text for c in r.cells.values()))
    )
    return evolve(section, rows=rows, count=len(rows))


async def needs_you(
    uow: UnitOfWorkProtocol, reader: UUID, q: str | None = None
) -> NeedsYou:
    s = Sheet(await read_home(uow), reader)
    words = s.words
    lines = needs_you_lines(words)
    mine, ours, blocked = decisions_for(words)
    decide = [*mine, *ours]
    captures = sorted(
        (c for c in await uow.captures.list_all() if c.is_open),
        key=lambda c: (c.person_id != reader, -c.captured_at.timestamp()),
    )
    text = (q or "").strip()
    sections = [
        Section(
            key="to_do",
            title="To do",
            count=len(lines),
            rows=tuple(_line_row(s, x, "to_do", _to_do_why(s, x)) for x in lines),
            color="primary",
        ),
        Section(
            key="to_decide",
            title="To decide",
            count=len(decide),
            rows=tuple(
                _line_row(s, x, "to_decide", _decide_why(s, x.item)) for x in decide
            ),
            color="warning",
            meta=count_of(
                blocked, "more waits on other items", "more wait on other items"
            )
            if blocked
            else None,
        ),
        Section(
            key="captures_to_file",
            title="Captures to file",
            count=len(captures),
            rows=tuple(_capture_row(s, c) for c in captures),
            color="neutral",
        ),
        await _agent_section(uow, s),
    ]
    shown = tuple(_searched(x, text) for x in sections)
    name = s.name(reader)
    next_day = next_date_for(words)
    lead = (
        f"{len(lines)} to do and {len(decide)} to decide. The rest waits under its project."
        if lines or decide
        else "Nothing to do now."
        + (f" {name}'s next date is {s.day(next_day)}." if next_day else "")
    )
    return NeedsYou(
        lead=lead,
        imported=imported_line(words),
        q=text or None,
        columns=_NEEDS_COLUMNS,
        sections=tuple(x for x in shown if x.rows),
        empty=Empty(
            title=f'Nothing here matches "{text}".',
            hint="Search Tasks or Decisions for all open work.",
        )
        if text
        else Empty(
            title=f"Nothing needs {name} now.",
            hint="Tasks show here when a date comes within 14 days or an ask needs "
            f"chasing; decisions, when they are {name}'s to make.",
        ),
    )


# -- Counts, summary, and pickers ---------------------------------------------------


@define(frozen=True, slots=True, kw_only=True)
class PageCount:
    page: str
    count: int | None
    attention: bool


async def home_counts(uow: UnitOfWorkProtocol, reader: UUID) -> tuple[PageCount, ...]:
    """Each Home page's count for the menu, as the module's docstring gives it."""
    s = Sheet(await read_home(uow), reader)
    read = s.read
    lines = needs_you_lines(s.words)
    mine, ours, _ = decisions_for(s.words)
    projects, tasks, decisions = (
        _of_type(s, kind) for kind in ("project", "task", "decision")
    )
    to_file = sum(1 for c in await uow.captures.list_all() if c.is_open)
    agents = len((await recent_agent_writes(uow, read, reader))[0])
    needs = len(lines) + len(mine) + len(ours)
    to_decide = decision_spec(s, decisions).view_count("mine", decisions)

    def counted(page: str, count: int | None, *, attention: bool = False) -> PageCount:
        return PageCount(page=page, count=count, attention=attention and bool(count))

    return (
        counted("needs_you", needs, attention=True),
        counted("projects", project_spec(s).view_count("open", projects)),
        counted("tasks", task_spec(s, tasks).view_count("open", tasks)),
        counted("decisions", to_decide, attention=True),
        counted("people", None),
        counted("places", None),
        counted("captures", to_file, attention=True),
        counted("review", agents, attention=True),
    )


async def home_summary(uow: UnitOfWorkProtocol, reader: UUID) -> list[Line]:
    """The lines of the reader's Needs you, To do: the Dashboard's Home card shows
    their count and the first."""
    return needs_you_lines(Words(await read_home(uow), reader))


@define(frozen=True, slots=True, kw_only=True)
class PickerItem:
    id: UUID
    ref: str
    title: str
    type: ItemType
    project_id: UUID | None


@define(frozen=True, slots=True, kw_only=True)
class PickerChoice:
    """One choice: its value, words, and what helps tell it apart."""

    value: str
    label: str
    detail: str | None = None
    kind: str | None = None
    color: Color | None = None
    avatar: Avatar | None = None


@define(frozen=True, slots=True, kw_only=True)
class Pickers:
    people: tuple[PickerChoice, ...]
    parties: tuple[PickerChoice, ...]
    places: tuple[PickerChoice, ...]
    projects: tuple[PickerChoice, ...]
    phases: tuple[PickerChoice, ...]
    priorities: tuple[PickerChoice, ...]
    items: tuple[PickerItem, ...]


def _party_choice(s: Sheet, party: Party) -> PickerChoice:
    return PickerChoice(
        value=str(party.id),
        label=party.name,
        detail=party.trade,
        kind=party.kind,
        avatar=s.party_avatar(party),
    )


async def home_pickers(uow: UnitOfWorkProtocol, reader: UUID) -> Pickers:
    """The choices the Home pickers offer: people, parties with their kind, places,
    open projects, phases, priorities, and the items a blocker may name."""
    s = Sheet(await read_home(uow), reader)
    read = s.read
    live = _in_order(s, [i for i in read.items.values() if i.status != "merged"])
    return Pickers(
        people=tuple(
            PickerChoice(value=str(p), label=s.name(p), avatar=s.person_avatar(p))
            for p in sorted(read.names, key=s.person_rank.__getitem__)
        ),
        parties=tuple(
            _party_choice(s, p)
            for p in sorted(read.parties.values(), key=lambda p: p.name.casefold())
        ),
        places=tuple(
            PickerChoice(
                value=str(p.id),
                label=p.name,
                detail=parent.name
                if p.part_of_id and (parent := read.places.get(p.part_of_id))
                else None,
            )
            for p in sorted(read.places.values(), key=lambda p: p.name.casefold())
        ),
        projects=tuple(
            PickerChoice(value=str(p.id), label=p.title)
            for p in live
            if p.type == "project" and p.status in UNFINISHED_STATUSES
        ),
        phases=tuple(
            PickerChoice(value=str(p.id), label=p.name, color=phase_color(s, p.id))
            for p in read.phases
        ),
        priorities=tuple(
            PickerChoice(value=p, label=PRIORITY_LABELS[p]) for p in PRIORITIES
        ),
        items=tuple(
            PickerItem(
                id=i.id,
                ref=format_ref(i.ref),
                title=i.title,
                type=i.type,
                project_id=p.id if (p := s.project(i)) else None,
            )
            for i in live
        ),
    )
