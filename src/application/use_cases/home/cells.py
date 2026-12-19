"""Each Home record's cells, in words, for one reader: the status, who, dates, links,
progress, and health a table, an outline, or a record shows.

A cell says whether it can be edited, and with what: a status takes the statuses a
plain write may move it to (``may_move``); who does a task takes a party; a project's
owner a person, its phase a phase, its priority a priority; a title takes text. A date
on an item (a target) needs a why; one of its dates (start, finish, booked) needs a why
and a source. A value the record takes from elsewhere (a task's project, owner, or
phase), or that is not one value (a firm due names who set it and what a miss costs;
a decision's decide-by is computed), is not edited in the cell.
"""

from collections.abc import Mapping, Sequence
from datetime import date, datetime
from itertools import starmap
from typing import Final
from uuid import UUID

from attrs import evolve

from src.application.use_cases.home.first_view import (
    Words,
    behind_a_choice,
    chooser,
    chose,
    closing,
    decided_by,
    health_reason,
    holds_words,
    is_next,
    may_be_done,
    party_name,
    progress_of,
    project_key,
    task_key,
)
from src.application.use_cases.home.history import STATUS_LABELS, dotted
from src.application.use_cases.home.reads import SETTLED, HomeRead
from src.application.use_cases.home.table import (
    Action,
    ActionKey,
    Avatar,
    Cell,
    Choice,
    Flag,
    Link,
    Picker,
    Row,
    Tone,
    Write,
    progress,
)
from src.domain.entities.home import (
    BOTH,
    ITEM_STATUSES,
    NOT_RECORDED,
    UNFINISHED_STATUSES,
    DateKind,
    Item,
    ItemStatus,
    Party,
    PartyKind,
    Phase,
    Place,
    Priority,
    ancestors,
    format_ref,
    owner_source,
    people_of,
)
from src.domain.home_status import Health, ItemState, day_text, tasks_waiting_on
from src.domain.home_tiers import may_move

_MUTED: Final = "muted"
# The state of an item behind an unfinished step; its words say so.
AFTER_A_STEP: Final = "blocked"
# A task's or option's state in words, with its tone.
_TASK_STATES: Final[Mapping[ItemState, tuple[str, Tone]]] = {
    "ready": ("Ready", "primary"),
    "underway": ("Underway", "primary"),
    "waiting": ("Waiting", "warning"),
    "late": ("Late", "destructive"),
    AFTER_A_STEP: ("After a step", _MUTED),
    "inactive": ("Waits on a choice", _MUTED),
    "decided": ("Chosen", "primary"),
}
_PROJECT_STATES: Final[Mapping[ItemState, tuple[str, Tone]]] = {
    "not_started": ("Not started", _MUTED),
    "underway": ("Underway", "primary"),
}
_DECISION_STATES: Final[Mapping[ItemState, tuple[str, Tone]]] = {
    "open": ("To decide", "warning"),
    "late": ("Late", "destructive"),
    AFTER_A_STEP: ("After a step", _MUTED),
    "final": ("Decided", "primary"),
}
YOUR_MOVE: Final = "Your move"
# A decision's deciders when not one person: the key of either of us, and the words.
EITHER: Final = "either"
DECIDERS: Final = {BOTH: "Both of us", EITHER: "Either of us"}
HEALTH: Final[Mapping[Health, tuple[str, Tone]]] = {
    "late": ("Late", "destructive"),
    "at_risk": ("At risk", "warning"),
    "not_known": ("Unknown", _MUTED),
    "on_track": ("On track", "primary"),
}
PRIORITY_LABELS: Final[Mapping[Priority, str]] = {
    "must": "Must",
    "should": "Should",
    "could": "Could",
    "wont": "Won't",
}
PICK_LABELS: Final = {"one": "One", "any": "Any"}
PARTY_KINDS: Final[Mapping[PartyKind, str]] = {
    "person": "Person",
    "firm": "Firm",
    "agency": "Agency",
    "group": "Group",
    "agent": "Agent",
    "other": "Other",
}
# What a task's next date is, when it is not a due.
_NEXT_DATE_WORDS: Final[Mapping[str, tuple[str | None, DateKind]]] = {
    "Due": (None, "finish"),
    "Booked": ("booked", "booked"),
    "Starts": ("starts", "start"),
    "Was to start": ("was to start", "start"),
}
NOBODY: Final = "Nobody yet"
# The places a cell names before it counts the rest.
_SHOWN: Final = 3


def initials(name: str) -> str:
    return name.strip()[:1].upper()


def some_names(found: Sequence[str]) -> str | None:
    """Names, the first few in full and a count of the rest ("Roof, Gutters +4")."""
    if not found:
        return None
    rest = len(found) - _SHOWN
    return ", ".join(found[:_SHOWN]) + (f" +{rest}" if rest > 0 else "")


def day_cell(
    day: date | None, today: date, *, late: bool = False, detail: str | None = None
) -> Cell:
    """A day as a date cell, late in the destructive tone (the status says Late)."""
    if day is None:
        return Cell()
    return Cell(
        text=day_text(day, today),
        value=day.isoformat(),
        tone="destructive" if late else None,
        detail=detail,
    )


class Sheet:
    """One reader's words and cells over one home read, with the indexes a list reads
    built once: each item's place in the outline (``order``) and depth under its
    project, its places, its project, and each person's avatar tone."""

    def __init__(self, read: HomeRead, reader: UUID) -> None:
        self.read = read
        self.reader = reader
        self.words = Words(read, reader)
        self.today = read.now.date()
        people = sorted(read.names, key=lambda p: (read.names[p].casefold(), str(p)))
        self.person_rank = {p: n for n, p in enumerate(people)}
        self.phases = {p.id: p for p in read.phases}
        places: dict[UUID, list[Place]] = {}
        for ip in read.item_places:
            places.setdefault(ip.item_id, []).append(read.places[ip.place_id])
        self.places_of = {
            i: sorted(found, key=lambda p: p.name.casefold())
            for i, found in places.items()
        }
        self._projects: dict[UUID, Item | None] = {}
        self.order: dict[UUID, int] = {}
        self.depth: dict[UUID, int] = {}
        self._outline()

    def _outline(self) -> None:
        """Each item's place in the outline: projects in their order, each followed
        by its steps by position (none last, then by when they were added), each
        step's own steps under it."""

        def step_key(item: Item) -> tuple[bool, int, datetime]:
            return (item.position is None, item.position or 0, item.created_at)

        def walk(item: Item, depth: int) -> None:
            self.order[item.id] = len(self.order)
            self.depth[item.id] = depth
            for kid in sorted(self.read.home.children(item.id), key=step_key):
                walk(kid, depth + 1)

        projects = [i for i in self.read.items.values() if i.type == "project"]
        for project in sorted(projects, key=project_key(self.read)):
            walk(project, 0)

    def project(self, item: Item) -> Item | None:
        """The project the item is in, or is."""
        if item.id not in self._projects:
            self._projects[item.id] = self.words.project_of(item)
        return self._projects[item.id]

    def phase(self, item: Item) -> Phase | None:
        """The phase of the item's project."""
        project = self.project(item)
        return (
            self.phases.get(project.phase_id) if project and project.phase_id else None
        )

    def name(self, person_id: UUID | None) -> str:
        return self.words.name(person_id)

    def day(self, value: date) -> str:
        return self.words.day(value)

    def person_avatar(self, person_id: UUID) -> Avatar:
        rank = self.person_rank.get(person_id, 0)
        return Avatar(
            initials(self.name(person_id)), "person_1" if rank else "person_0"
        )

    def party_avatar(self, party: Party) -> Avatar:
        """A household person's tone for a party that stands for one of them, "both"
        for one that stands for both, "agent" for an agent, else "firm"."""
        if party.kind == "agent":
            return Avatar(initials(party.name), "agent")
        people = people_of(party, self.read.parties.values())
        if len(people) == 1:
            return Avatar(initials(party.name), self.person_avatar(people[0]).tone)
        if people:
            return Avatar(initials(party.name), "both")
        return Avatar(initials(party.name), "firm")

    def both_avatar(self, joined: str) -> Avatar:
        """Both people, initials joined by ``joined`` ("A+B" both, "A/B" either)."""
        names = sorted(self.read.names, key=self.person_rank.__getitem__)
        return Avatar(joined.join(initials(self.name(p)) for p in names), "both")

    def link(self, item: Item) -> Link:
        return Link(item.type, item.id)

    def state_words(self, item: Item) -> tuple[str, Tone]:
        """The item's state in words, with its tone, as every page shows it."""
        state = self.read.views[item.id].state
        if item.type == "decision":
            return self._decision_state(item, state)
        table = _PROJECT_STATES if item.type == "project" else _TASK_STATES
        if item.type == "option" and item.status == "dropped":
            return "Not chosen", _MUTED
        if item.type == "option" and state == "inactive":
            return "Open", _MUTED
        if state == "inactive" and any(
            a.type == "option" and a.status == "dropped"
            for a in ancestors(item, self.read.items)
        ):
            return "Option not chosen", _MUTED
        if state in table:
            return table[state]
        return STATUS_LABELS.get(state, state), _MUTED

    def _decision_state(self, item: Item, state: ItemState) -> tuple[str, Tone]:
        if state == "decided" and item.decided_by != NOT_RECORDED:
            if chooser(self.words, item) == self.reader:
                other = next((p for p in self.read.names if p != self.reader), None)
                return f"{self.name(other)} to confirm", _MUTED
            return YOUR_MOVE, "warning"
        if state == "decided":
            return "Decided", "primary"
        if state in _DECISION_STATES:
            return _DECISION_STATES[state]
        return STATUS_LABELS.get(state, state), _MUTED

    def flags(self, item: Item) -> tuple[Flag, ...]:
        return tuple(
            Flag(words=w, tone="warning") for w in self.read.views[item.id].notes
        )

    def row(
        self,
        item: Item,
        group_key: str,
        cells: Mapping[str, Cell],
        *,
        completes: bool | None = None,
    ) -> Row:
        """An item's row: its place in the outline, flags, its mark's write (none with
        ``completes`` False), and a phone line."""
        who = cells.get("who")
        when = cells.get("due") or cells.get("when")
        toggle = None if completes is False else toggle_action(self, item)
        return Row(
            id=item.id,
            type=item.type,
            ref=format_ref(item.ref),
            link=self.link(item),
            group_key=group_key,
            parent_id=item.parent_id,
            depth=self.depth.get(item.id, 0),
            done=is_settled(item),
            toggle=toggle,
            flags=self.flags(item),
            cells=cells,
            position=item.position,
            has_children=bool(self.read.home.children(item.id)),
            meta=dotted(
                self.state_words(item)[0],
                who.text if who else None,
                when.text if when else None,
            ),
        )

    def live_under(self, project: Item) -> list[Item]:
        """The open work under a project, not behind a pending choice, in outline
        order."""
        return sorted(
            (
                i
                for i in self.read.home.descendants(project.id)
                if i.status in UNFINISHED_STATUSES
                and i.type in {"task", "decision"}
                and not behind_a_choice(self.read, i)
            ),
            key=lambda i: self.order.get(i.id, 0),
        )


def party_cell(s: Sheet, party_id: UUID | None, detail: str | None = None) -> Cell:
    party = s.read.parties.get(party_id) if party_id else None
    if party is None:
        return Cell()
    return Cell(
        text=party.name,
        value=str(party.id),
        link=Link("party", party.id),
        avatar=s.party_avatar(party),
        detail=detail,
    )


def item_cell(s: Sheet, item: Item | None, *, after: bool = False) -> Cell:
    """An item by its title; with ``after``, as what the row comes after
    ("After: Book a start date")."""
    if item is None:
        return Cell()
    return Cell(
        text=f"After: {item.title}" if after else item.title,
        value=str(item.id),
        title=item.title,
        link=s.link(item),
    )


def phase_cell(phase: Phase | None, *, editable: bool = False) -> Cell:
    picker = (
        Picker(
            kind="phase",
            pickers_key="phases",
            write=Write(route="item", field="phase_id"),
        )
        if editable
        else None
    )
    if phase is None:
        return Cell(editable=editable, picker=picker)
    return Cell(
        text=phase.name,
        value=str(phase.id),
        link=Link("phase", phase.id),
        editable=editable,
        picker=picker,
    )


def places_cell(s: Sheet, item: Item) -> Cell:
    """The first place and a count of the rest ("Roof", "+1")."""
    found = s.places_of.get(item.id, [])
    if not found:
        return Cell()
    return Cell(
        text=found[0].name,
        value=str(found[0].id),
        title=", ".join(p.name for p in found),
        link=Link("place", found[0].id),
        detail=f"+{len(found) - 1}" if len(found) > 1 else None,
    )


def status_cell(s: Sheet, item: Item) -> Cell:
    """The state in words; edited as the stored status, to the statuses a plain
    write may move it to."""
    words, tone = s.state_words(item)
    settable = [
        status
        for status in ITEM_STATUSES
        if status != item.status
        and may_move(item.type, item.status, status)
        and (status != "done" or may_be_done(s.read, item))
    ]
    return Cell(
        text=words,
        value=item.status,
        tone=tone,
        editable=bool(settable),
        picker=Picker(
            kind="status",
            write=Write(route="item", field="status"),
            choices=tuple(
                Choice(status, STATUS_LABELS[status])
                for status in (item.status, *settable)
            ),
        )
        if settable
        else None,
    )


def title_cell(s: Sheet, item: Item, detail: str | None = None) -> Cell:
    return Cell(
        text=item.title,
        value=item.title,
        title=item.title,
        detail=detail,
        link=s.link(item),
        editable=True,
        picker=Picker(kind="text", write=Write(route="item", field="title")),
    )


def doer_cell(s: Sheet, item: Item) -> Cell:
    """Who does a task: its doer, with the doer's trade; "Nobody yet" without one."""
    party = s.read.parties.get(item.doer_party_id) if item.doer_party_id else None
    picker = Picker(
        kind="party",
        pickers_key="parties",
        write=Write(route="item", field="doer_party_id"),
    )
    if party is None:
        return Cell(text=NOBODY, tone=_MUTED, editable=True, picker=picker)
    return evolve(party_cell(s, party.id, party.trade), editable=True, picker=picker)


def decides_cell(s: Sheet, decision: Item) -> Cell:
    """Who decides a decision, by its rule: one of us, both, or either."""
    rule = decision.decided_by
    if rule == BOTH:
        return Cell(text=DECIDERS[BOTH], value=BOTH, avatar=s.both_avatar("+"))
    if rule is None or rule == NOT_RECORDED:
        return Cell(text=DECIDERS[EITHER], value=rule, avatar=s.both_avatar("/"))
    person = UUID(rule)
    return Cell(text=s.name(person), value=rule, avatar=s.person_avatar(person))


def owner_cell(s: Sheet, item: Item) -> Cell:
    """The item's owner (``owner_of``), editable on a project or decision, with the
    item it comes from when that is not the item itself ("from the project")."""
    source = owner_source(item, s.read.items)
    own = item.type in {"project", "decision"}
    picker = (
        Picker(
            kind="party",
            pickers_key="people",
            write=Write(route="item", field="owner_person_id"),
        )
        if own
        else None
    )
    if source is None or source.owner_person_id is None:
        return Cell(editable=own, picker=picker)
    person = source.owner_person_id
    return Cell(
        text=s.name(person),
        value=str(person),
        avatar=s.person_avatar(person),
        detail=None if source is item else f"from the {source.type}",
        editable=own,
        picker=picker,
    )


def due_cell(s: Sheet, item: Item) -> Cell:
    """A task's next date (``Words.next_date``), late once passed; it is edited as
    the date it is, a firm due not at all (it names who set it). With none, the
    cell sets the finish."""
    found = s.words.next_date(item)
    if found is not None and item.firm_due == found[1] and found[0] == "Due":
        return day_cell(found[1], s.today, late=passed(s, item, found[1]))
    detail, kind = _NEXT_DATE_WORDS[found[0]] if found else (None, "finish")
    cell = (
        day_cell(found[1], s.today, late=passed(s, item, found[1]), detail=detail)
        if found
        else Cell()
    )
    return evolve(
        cell,
        editable=True,
        picker=Picker(
            kind="date",
            write=Write(route="item_date", date_kind=kind),
            why_required=True,
            source_required=True,
        ),
    )


def passed(s: Sheet, item: Item, day: date) -> bool:
    """Whether a day of an open item passed: the one lateness rule of the cells."""
    return day < s.today and item.status in UNFINISHED_STATUSES


def target_cell(s: Sheet, item: Item) -> Cell:
    """A project's target, a date on the item: moving it needs a why."""
    cell = day_cell(
        item.target,
        s.today,
        late=item.target is not None and passed(s, item, item.target),
    )
    return evolve(
        cell,
        editable=True,
        picker=Picker(
            kind="date",
            write=Write(route="item", field="target"),
            why_required=True,
        ),
    )


def decide_by_cell(s: Sheet, decision: Item) -> Cell:
    day = s.read.views[decision.id].decide_by
    return day_cell(day, s.today, late=day is not None and passed(s, decision, day))


def firm_due_cell(s: Sheet, item: Item) -> Cell:
    if item.firm_due is None:
        return Cell()
    setter = party_name(s.read, item.firm_due_set_by_party_id)
    return evolve(
        day_cell(item.firm_due, s.today, late=passed(s, item, item.firm_due)),
        title=f"Set by {setter}; a miss costs {item.miss_cost}",
    )


def waits_cell(s: Sheet, item: Item, who: UUID | None) -> Cell:
    """What a task or decision waits on: the first item it comes after, else the
    party it waits on, with when that was asked (``ask_parts``; ``who`` is the party
    the row's Who cell shows). Never empty while it waits."""
    after = s.words.after(item)
    if after is not None:
        # The status of a row behind a step says so ("After a step"): the cell then
        # names the step alone.
        return item_cell(s, after, after=s.read.views[item.id].state != AFTER_A_STEP)
    if item.waiting_on_party_id is None:
        return Cell()
    shown, asked = ask_parts(s, item, who)
    if shown is not None:
        return party_cell(s, shown.id, asked)
    party = item.waiting_on_party_id
    return Cell(text=asked, value=str(party), link=Link("party", party))


def ask_parts(
    s: Sheet, item: Item, who: UUID | None
) -> tuple[Party | None, str | None]:
    """A wait on a party, in words beside the row's Who (``who``, the party that cell
    shows): the party, and when it was asked ("asked Dec 2"). The party is left out
    only when the Who cell names it and there is an ask day to say ("Asked Dec 2").
    Lateness is the status's and the date's to show."""
    pid = item.waiting_on_party_id
    party = s.read.parties.get(pid) if pid else None
    day = s.day(item.asked_on) if item.asked_on else None
    if day is not None and (party is None or party.id == who):
        return None, f"Asked {day}"
    return party, f"asked {day}" if day else None


def project_cell(s: Sheet, item: Item) -> Cell:
    return item_cell(s, s.project(item))


def at_cell(s: Sheet, at: datetime | None) -> Cell:
    """A time as a date cell, by the day it falls on."""
    return Cell(text=s.day(at), value=at.isoformat()) if at else Cell()


def changed_cell(s: Sheet, item: Item) -> Cell:
    return at_cell(s, s.read.home.last_changed.get(item.id))


def closed_cell(s: Sheet, item: Item) -> Cell:
    """When a person or an agent closed or settled the item, if known."""
    change = closing(s.words, item) if item.is_resolved else None
    return at_cell(s, change.at if change else None)


def waits_confirmation(decision: Item) -> bool:
    """A Decided decision with a decider waits on a confirmation (Final)."""
    return (
        decision.type == "decision"
        and decision.status == "decided"
        and decision.decided_by != NOT_RECORDED
    )


def is_settled(item: Item) -> bool:
    """Nothing is left to do or decide: the item is resolved, and not a decision that
    waits on a confirmation, which is open work."""
    return item.is_resolved and not waits_confirmation(item)


def status_action(
    key: ActionKey, label: str, item: Item, to: ItemStatus, *, primary: bool = False
) -> Action:
    """An action that sets the item's status ``to``, expecting the one it has."""
    return Action(
        key=key,
        label=label,
        target_id=item.id,
        primary=primary,
        defaults={"status": to},
        expect_status=item.status,
    )


def answers(item: Item) -> tuple[Action, ...]:
    """Yes and No to a Proposed item: Yes opens it, No drops it; none otherwise."""
    if item.status != "proposed":
        return ()
    return (
        status_action("yes", "Yes", item, "open", primary=True),
        status_action("no", "No", item, "dropped"),
    )


def toggle_action(s: Sheet, item: Item) -> Action | None:
    """The write of the item's mark, when the reader may toggle its done state: an
    open task to done when the write accepts it (``may_be_done``), a done task back
    to open."""
    if item.type != "task" or item.status not in {"open", "done"}:
        return None
    if item.status == "done":
        return status_action("reopen", "Reopen", item, "open")
    return (
        status_action("done", "Mark done", item, "done")
        if may_be_done(s.read, item)
        else None
    )


def progress_cell(s: Sheet, *projects: Item) -> Cell:
    """The projects' tasks done of all, as a bar; blank until one is done."""
    bars = [progress_of(s.read, p) for p in projects]
    done, total = sum(b[0] for b in bars), sum(b[1] for b in bars)
    if not done:
        return Cell()
    bar = progress(done, total)
    return Cell(text=bar.words, progress=bar)


def health_cell(s: Sheet, project: Item) -> Cell:
    """A project's health for the pages ("Unknown: 3 tasks have no date")."""
    health = s.read.views[project.id].health
    if health is None:
        return Cell()
    words, tone = HEALTH[health]
    reason = health_reason(s.words, project)
    return Cell(
        text=words,
        value=health,
        tone=tone,
        title=f"{words}: {reason}" if reason else words,
    )


def priority_cell(project: Item) -> Cell:
    return Cell(
        text=PRIORITY_LABELS[project.priority] if project.priority else None,
        value=project.priority,
        editable=True,
        picker=Picker(
            kind="priority",
            write=Write(route="item", field="priority"),
            choices=(
                *starmap(Choice, PRIORITY_LABELS.items()),
                Choice(None, "No priority"),
            ),
        ),
    )


def next_step_cell(s: Sheet, project: Item) -> Cell:
    """The project's next step: of its tasks to do next (``is_next``), the first in
    the order of Needs you (``task_key``)."""
    ahead = [
        item
        for item in s.live_under(project)
        if item.type == "task" and is_next(s.read, item)
    ]
    if not ahead:
        return Cell()
    return item_cell(s, min(ahead, key=lambda i: task_key(s.words, i)))


def project_waits_cell(s: Sheet, project: Item) -> Cell:
    """What a project waits on, in plain words: its first late step, else its first
    decision to make, else the first party its work waits on."""
    live = s.live_under(project)
    views = s.read.views
    late = next((i for i in live if views[i.id].state == "late"), None)
    if late is not None:
        return item_cell(s, late)
    decision = next(
        (i for i in live if i.type == "decision" and views[i.id].state == "open"),
        None,
    )
    if decision is not None:
        return item_cell(s, decision)
    waiting = next((i for i in live if i.waiting_on_party_id), None)
    return waits_cell(s, waiting, None) if waiting else Cell()


def holds_cell(s: Sheet, project: Item) -> Cell:
    """What a Done project holds."""
    if project.status != "done":
        return Cell()
    return Cell(text=holds_words(s.read, project) or None)


def decision_title_cell(s: Sheet, decision: Item) -> Cell:
    """A settled decision's title carries what it chose."""
    settled = decision.status in SETTLED
    return title_cell(s, decision, chose(s.words, decision) if settled else None)


def count_cell(n: int) -> Cell:
    """A count; blank at none."""
    return Cell(text=str(n) if n else None, value=n)


def waiting_work_cell(s: Sheet, decision: Item) -> Cell:
    return count_cell(tasks_waiting_on(s.read.home, decision.id))


def decided_cell(s: Sheet, decision: Item) -> Cell:
    """Who decided a settled decision, and when ("Alice · Dec 3")."""
    found = (
        decided_by(s.read, decision, s.read.settled.get(decision.id))
        if decision.status in SETTLED
        else None
    )
    if found is None:
        return Cell()
    person, day = found
    return Cell(text=dotted(s.name(person) if person else DECIDERS[BOTH], day))


def pick_cell(decision: Item) -> Cell:
    return Cell(text=PICK_LABELS.get(decision.pick or ""), value=decision.pick)
