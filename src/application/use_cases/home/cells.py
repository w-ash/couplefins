"""Each Home record's cells, in words, for one reader: the status, who, dates, links,
progress, and health a table, an outline, or a record shows.

A cell that can be edited carries its picker: a status takes the statuses a plain write
may move it to (``may_move``); who does a task takes a party; a project's owner a
person, its phase a phase, its priority a priority; a step's project another project. A
date that holds a value needs a why to move or clear; one of an item's dates (start,
finish, booked, started) needs a source too. What a record takes from elsewhere (a
task's owner or phase) or computes, and a title, which opens its record, have none.
"""

from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime
from itertools import starmap
from typing import Final, Literal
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
    may_set,
    party_name,
    progress_of,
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
    LabelledPicker,
    Link,
    Picker,
    PickersKey,
    Row,
    Tone,
    Write,
    WriteRoute,
    progress,
)
from src.domain.entities.home import (
    BOTH,
    ITEM_STATUSES,
    NOT_RECORDED,
    OWNERLESS_STATUSES,
    UNFINISHED_STATUSES,
    DateKind,
    Item,
    ItemDate,
    ItemStatus,
    Party,
    PartyKind,
    Phase,
    Pick,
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
    AFTER_A_STEP: ("Blocked", _MUTED),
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
    AFTER_A_STEP: ("Blocked", _MUTED),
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
PICK_LABELS: Final[Mapping[Pick, str]] = {"one": "One", "any": "Any"}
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
# The choice of no person or party.
NO_ONE: Final = "No one"
NO_PHASE: Final = "No phase"
NO_PRIORITY: Final = "No priority"
# The choice of no record to be part of, or to fall back to.
NONE: Final = "None"
SET_BY: Final = "Set by"
_SETTER: Final = "firm_due_set_by_party_id"
# The places a cell names before it counts the rest.
_SHOWN: Final = 3


def initials(name: str) -> str:
    return name.strip()[:1].upper()


def by_name[R: (Party, Place)](records: Iterable[R]) -> list[R]:
    return sorted(records, key=lambda r: r.name.casefold())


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
        self.people_choices = tuple(
            Choice(str(p), self.name(p))
            for p in sorted(read.names, key=self.person_rank.__getitem__)
        )
        self.phase_choices = (
            *(Choice(str(p.id), p.name) for p in read.phases),
            Choice(None, NO_PHASE),
        )
        places: dict[UUID, list[Place]] = {}
        for ip in read.item_places:
            places.setdefault(ip.item_id, []).append(read.places[ip.place_id])
        self.places_of = {i: by_name(found) for i, found in places.items()}
        self._projects: dict[UUID, Item | None] = {}
        outline = read.outline
        self.order = {item.id: n for n, (item, _) in enumerate(outline)}
        self.depth = {item.id: depth for item, depth in outline}

    def in_order(self, items: Iterable[Item]) -> list[Item]:
        """The items in the Home pages' order."""
        return sorted(items, key=lambda i: self.order.get(i.id, 0))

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

    def date_of(self, item: Item, kind: DateKind) -> ItemDate | None:
        """One of the item's dates as stored, with its source."""
        return self.read.home.dates.get(item.id, {}).get(kind)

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
            meta=dotted(
                self.state_words(item)[0],
                who.text if who else None,
                when.text if when else None,
            ),
        )

    def live_under(self, project: Item) -> list[Item]:
        """The open work under a project, not behind a pending choice, in outline
        order."""
        return [
            i
            for i in self.read.home.descendants(project.id)
            if i.status in UNFINISHED_STATUSES
            and i.type in {"task", "decision"}
            and not behind_a_choice(self.read, i)
        ]


def person_cell(s: Sheet, person: UUID) -> Cell:
    return Cell(text=s.name(person), value=str(person), avatar=s.person_avatar(person))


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


def menu(field: str, choices: Iterable[Choice], route: WriteRoute = "item") -> Picker:
    """A picker of a field from a short list."""
    return Picker(
        kind="choice", write=Write(route=route, field=field), choices=tuple(choices)
    )


def search_picker(
    write: Write, key: PickersKey, none: str | None, omits: tuple[UUID, ...] = ()
) -> Picker:
    """A picker from a list to search, less the records it ``omits``; ``none`` words the
    choice of none, if it has one."""
    return Picker(
        kind="search",
        pickers_key=key,
        omits=omits,
        write=write,
        choices=(Choice(None, none),) if none else (),
    )


def text_picker(
    field: str,
    route: WriteRoute = "item",
    *,
    nullable: bool = False,
    separator: str | None = None,
) -> Picker:
    return Picker(
        kind="text",
        write=Write(route=route, field=field),
        nullable=nullable,
        separator=separator,
    )


def text_cell(
    text: str | None,
    field: str,
    route: WriteRoute = "item",
    *,
    separator: str | None = None,
) -> Cell:
    """A text that may be empty, edited as it is."""
    picker = text_picker(field, route, nullable=True, separator=separator)
    return Cell(text=text or None, value=text or None, picker=picker)


def date_picker(
    field: str, value: date | None, *, nullable: bool = True, past: bool = False
) -> Picker:
    """A picker of a date on the item: one it holds needs a why to move or clear."""
    return Picker(
        kind="date",
        write=Write(route="item", field=field),
        nullable=nullable,
        why_required=value is not None,
        past=past,
    )


def item_date_picker(kind: DateKind, found: ItemDate | None) -> Picker:
    """A picker of one of an item's dates, which names its source; ``found`` is the date
    stored now."""
    return Picker(
        kind="date",
        write=Write(route="item_date", date_kind=kind),
        nullable=True,
        why_required=found is not None and found.value is not None,
        source_required=True,
        source=found.source or None if found else None,
        past=kind == "started",
    )


def phase_cell(s: Sheet, item: Item) -> Cell:
    """The phase of the item's project, edited on the project."""
    phase = s.phase(item)
    cell = (
        Cell(text=phase.name, value=str(phase.id), link=Link("phase", phase.id))
        if phase
        else Cell()
    )
    if item.type != "project":
        return cell
    return evolve(cell, picker=menu("phase_id", s.phase_choices))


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


def state_cell(s: Sheet, item: Item) -> Cell:
    """The state in words, read only."""
    words, tone = s.state_words(item)
    return Cell(text=words, value=item.status, tone=tone)


def status_cell(s: Sheet, item: Item) -> Cell:
    """The state in words; edited as the stored status, to the statuses a plain
    write may move it to. The choice there is now reads as the cell does ("Late", for an
    open task)."""
    cell = state_cell(s, item)
    offered = [
        status
        for status in ITEM_STATUSES
        if status == item.status
        or (may_move(item.type, item.status, status) and may_set(s.read, item, status))
    ]
    if offered == [item.status]:
        return cell
    choices = (
        Choice(x, (x == item.status and cell.text) or STATUS_LABELS[x]) for x in offered
    )
    return evolve(cell, picker=menu("status", choices))


def title_cell(s: Sheet, item: Item, detail: str | None = None) -> Cell:
    return Cell(
        text=item.title,
        value=item.title,
        title=item.title,
        detail=detail,
        link=s.link(item),
    )


def doer_cell(s: Sheet, item: Item) -> Cell:
    """Who does a task: its doer, with the doer's trade; "Nobody yet" without one."""
    party = s.read.parties.get(item.doer_party_id) if item.doer_party_id else None
    picker = search_picker(
        Write(route="item", field="doer_party_id"), "parties", NO_ONE
    )
    if party is None:
        return Cell(text=NOBODY, tone=_MUTED, picker=picker)
    return evolve(party_cell(s, party.id, party.trade), picker=picker)


def decides_cell(s: Sheet, decision: Item) -> Cell:
    """Who decides a decision, by its rule: one of us, both, or either."""
    rule = decision.decided_by
    if rule == BOTH:
        cell = Cell(text=DECIDERS[BOTH], value=BOTH, avatar=s.both_avatar("+"))
    elif rule is None or rule == NOT_RECORDED:
        cell = Cell(text=DECIDERS[EITHER], value=rule, avatar=s.both_avatar("/"))
    else:
        cell = person_cell(s, UUID(rule))
    choices = (
        *s.people_choices,
        Choice(BOTH, DECIDERS[BOTH]),
        Choice(None, DECIDERS[EITHER]),
    )
    return evolve(cell, picker=menu("decided_by", choices))


def owner_cell(s: Sheet, item: Item) -> Cell:
    """The item's owner (``owner_of``), edited on a project or decision, with the item
    it comes from when that is not the item itself ("from the project"). Its value is
    the item's own owner, so one it takes from above can be made its own. No one owns it
    only where its status allows that."""
    source = owner_source(item, s.read.items)
    picker = None
    if item.type in {"project", "decision"}:
        none = (Choice(None, NO_ONE),) if item.status in OWNERLESS_STATUSES else ()
        picker = menu("owner_person_id", (*s.people_choices, *none))
    if source is None or source.owner_person_id is None:
        return Cell(picker=picker)
    return evolve(
        person_cell(s, source.owner_person_id),
        value=str(item.owner_person_id) if item.owner_person_id else None,
        detail=None if source is item else f"from the {source.type}",
        picker=picker,
    )


def due_cell(s: Sheet, item: Item) -> Cell:
    """A task's next date (``Words.next_date``), late once passed; it is edited as
    the date it is. With none, the cell sets the finish."""
    found = s.words.next_date(item)
    if found is None:
        return Cell(picker=item_date_picker("finish", s.date_of(item, "finish")))
    words, day = found
    if item.firm_due == day and words == "Due":
        return firm_due_cell(s, item)
    detail, kind = _NEXT_DATE_WORDS[words]
    return evolve(
        day_cell(day, s.today, late=passed(s, item, day), detail=detail),
        picker=item_date_picker(kind, s.date_of(item, kind)),
    )


def passed(s: Sheet, item: Item, day: date | None) -> bool:
    """Whether a day of an open item passed: the one lateness rule of the cells."""
    return day is not None and day < s.today and item.status in UNFINISHED_STATUSES


def target_cell(s: Sheet, item: Item) -> Cell:
    """The item's target."""
    return evolve(
        day_cell(item.target, s.today, late=passed(s, item, item.target)),
        picker=date_picker("target", item.target),
    )


def decide_by_cell(s: Sheet, decision: Item) -> Cell:
    """The day a decision is due: the first of its target and what needs the choice. It
    is edited as the target."""
    day = s.read.views[decision.id].decide_by
    return evolve(
        day_cell(day, s.today, late=passed(s, decision, day)),
        value=decision.target.isoformat() if decision.target else None,
        picker=date_picker("target", decision.target),
    )


def firm_due_cell(s: Sheet, item: Item) -> Cell:
    """A date someone outside set, with who set it: a first one asks who, and clearing
    it clears them."""
    setter = party_name(s.read, item.firm_due_set_by_party_id)
    return evolve(
        day_cell(item.firm_due, s.today, late=passed(s, item, item.firm_due)),
        title=f"{SET_BY} {setter}" if setter else None,
        picker=evolve(
            date_picker("firm_due", item.firm_due),
            write=Write(route="item", field="firm_due", also_clear={_SETTER: None}),
            next=LabelledPicker(label=SET_BY, picker=_setter_picker())
            if item.firm_due is None
            else None,
        ),
    )


def set_by_cell(s: Sheet, item: Item) -> Cell:
    """Who set the firm due; edited while there is one."""
    return evolve(
        party_cell(s, item.firm_due_set_by_party_id),
        picker=_setter_picker() if item.firm_due else None,
    )


def _setter_picker() -> Picker:
    return search_picker(Write(route="item", field=_SETTER), "parties", None)


def waits_cell(s: Sheet, item: Item, who: UUID | None) -> Cell:
    """What a task or decision waits on: the first item it comes after, else the
    party it waits on, with when that was asked (``ask_parts``; ``who`` is the party
    the row's Who cell shows). Never empty while it waits."""
    after = s.words.after(item)
    if after is not None:
        # The status of a row behind a step says so ("Blocked"): the cell then names
        # the step alone.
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


def waiting_on_cell(s: Sheet, item: Item) -> Cell:
    """The party the item waits on. A first wait is asked today; ending it clears its
    days."""
    waiting = item.waiting_on_party_id is not None
    write = Write(
        route="item",
        field="waiting_on_party_id",
        also={} if waiting else {"asked_on": s.today.isoformat()},
        also_clear={"asked_on": None, "expect_by": None},
    )
    return evolve(
        party_cell(s, item.waiting_on_party_id),
        picker=search_picker(write, "parties", NO_ONE),
    )


def wait_day_cell(
    s: Sheet, item: Item, field: Literal["asked_on", "expect_by"], *, late: bool = False
) -> Cell:
    """The day a wait was asked, which a wait always has, or its answer is expected;
    edited while the item waits."""
    day = item.asked_on if field == "asked_on" else item.expect_by
    waiting = item.waiting_on_party_id is not None
    return evolve(
        day_cell(day, s.today, late=late),
        picker=date_picker(
            field, day, nullable=field == "expect_by", past=field == "asked_on"
        )
        if waiting
        else None,
    )


def own_date_cell(s: Sheet, item: Item, kind: DateKind) -> Cell:
    """One of the item's dates, with its source."""
    found = s.date_of(item, kind)
    return evolve(
        day_cell(
            found.value if found else None,
            s.today,
            detail=found.source or None if found else None,
        ),
        picker=item_date_picker(kind, found),
    )


def lead_time_cell(item: Item) -> Cell:
    days = item.lead_time_days
    return Cell(
        text=None if days is None else str(days),
        value=days,
        picker=text_picker("lead_time_days", nullable=True),
    )


def is_open_step(s: Sheet, item: Item) -> bool:
    """Whether the item is directly under its project with something left to do or
    decide: it can be ordered among the project's steps, or put in another project."""
    parent = s.read.items.get(item.parent_id) if item.parent_id else None
    return parent is not None and parent.type == "project" and not is_settled(item)


def project_cell(s: Sheet, item: Item) -> Cell:
    """The item's project; edited on a step of it (``is_open_step``)."""
    cell = item_cell(s, s.project(item))
    if not is_open_step(s, item):
        return cell
    return evolve(
        cell,
        picker=search_picker(Write(route="parent"), "projects", None),
    )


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
    """The write of the item's mark, when the reader may toggle its done state and
    the write accepts it (``may_set``): an open task to done, a done task back to
    open."""
    if item.type != "task" or item.status not in {"open", "done"}:
        return None
    to = "open" if item.status == "done" else "done"
    if not may_set(s.read, item, to):
        return None
    if to == "open":
        return status_action("reopen", "Reopen", item, to)
    return status_action("done", "Mark done", item, to)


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
        picker=menu(
            "priority",
            (*choices_of(PRIORITY_LABELS), Choice(None, NO_PRIORITY)),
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
    return Cell(
        text=PICK_LABELS[decision.pick] if decision.pick else None,
        value=decision.pick,
        picker=menu("pick", choices_of(PICK_LABELS)),
    )


def fallback_cell(decision: Item, options: Sequence[Item]) -> Cell:
    """The option a decision falls back to, among its ``options``. One with a firm due
    always has one."""
    found = next((o for o in options if o.id == decision.fallback_option_id), None)
    none = () if decision.firm_due else (Choice(None, NONE),)
    return Cell(
        text=found.title if found else None,
        value=str(found.id) if found else None,
        picker=menu(
            "fallback_option_id",
            (*(Choice(str(o.id), o.title) for o in options), *none),
        )
        if options
        else None,
    )


def choices_of[K: str](labels: Mapping[K, str]) -> tuple[Choice, ...]:
    return tuple(starmap(Choice, labels.items()))
