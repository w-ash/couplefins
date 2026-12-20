"""One record for its panel or page (``GET /home/{kind}/{id}``): an item, a party, a
place, or a phase, in words.

A record carries its breadcrumb (from the general to the specific, the record left
out: the items above an item; a party's or a place's chain of what it is part of), its
title, its mark (whether it is done and can be marked done, its avatar, its color), its
status and flags, the actions a person takes on it, its fields as cells, its notes, its
lists of related records, how many entries its history holds, and, of a party or a
place, the raw values its form edits. A decision adds its pick, its options, and the
tree of the work under it.

An item's title, status, notes, and fields are edited where they are read: each one a
person sets carries its picker. It sends every field a person sets, set or not, so none
comes or goes with a save; ``more`` marks an empty one that waits behind "Show details".

The actions are keys from a fixed list the web maps to a write: ``reopen``, ``yes``,
``no``, ``chased`` (the ask was made again today), ``choose``, ``confirm``,
``reopen_choice``, ``change`` (a party or a place), ``links``, ``add_step``,
``add_decision``, ``add_option``, ``add_task``, and ``add_place``. None edits a field an
editor edits. One action is primary: the answer to a proposal (Yes, with No beside it),
else the likeliest next step.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Final, Literal, get_args
from uuid import UUID

from attrs import define, evolve

from src.application.use_cases.home.cells import (
    PARTY_KINDS,
    PICK_LABELS,
    SET_BY,
    Sheet,
    answers,
    by_name,
    changed_cell,
    day_cell,
    decide_by_cell,
    decided_cell,
    decides_cell,
    doer_cell,
    fallback_cell,
    firm_due_cell,
    health_cell,
    is_settled,
    lead_time_cell,
    next_step_cell,
    own_date_cell,
    owner_cell,
    party_cell,
    passed,
    phase_cell,
    pick_cell,
    places_cell,
    priority_cell,
    progress_cell,
    project_cell,
    set_by_cell,
    state_cell,
    status_action,
    status_cell,
    target_cell,
    text_picker,
    toggle_action,
    wait_day_cell,
    waiting_on_cell,
    waiting_work_cell,
)
from src.application.use_cases.home.first_view import DATE_LABELS, chose, count_of
from src.application.use_cases.home.history import read_words, word_history
from src.application.use_cases.home.lists import (
    is_now,
    key_of,
    of_type,
    phase_color,
    project_steps,
    status_key,
)
from src.application.use_cases.home.reads import SETTLED, HomeRead, read_home
from src.application.use_cases.home.record_lists import (
    chain_up,
    open_work,
    place_avatar,
    place_cell,
)
from src.application.use_cases.home.table import (
    Action,
    Avatar,
    Cell,
    CellKind,
    Color,
    Flag,
    Link,
    More,
    Picker,
    PickerChoice,
    RecordType,
    Tone,
)
from src.domain.entities.home import (
    DATE_KINDS,
    UNFINISHED_STATUSES,
    DateKind,
    Item,
    ItemType,
    Party,
    Phase,
    Pick,
    Place,
    ancestors,
)
from src.domain.exceptions import NotFoundError
from src.domain.home_graph import looping_blockers
from src.domain.home_status import tasks_waiting_on
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol

_RecordKindValues = Literal[
    "tasks", "projects", "decisions", "options", "parties", "places", "phases"
]
type RecordKind = _RecordKindValues
RECORD_KINDS: tuple[RecordKind, ...] = get_args(_RecordKindValues)
_ITEM_TYPES: Final[Mapping[str, ItemType]] = {
    "tasks": "task",
    "projects": "project",
    "decisions": "decision",
    "options": "option",
}
# The steps a project's record shows before it links to the rest.
_STEPS_MAX: Final = 7


@define(frozen=True, slots=True, kw_only=True)
class Crumb:
    words: str
    link: Link


@define(frozen=True, slots=True, kw_only=True)
class Field:
    """A field: its label, its cell, and the kind of cell it is, as a column's.
    ``more`` marks a field that waits behind "Show details": an empty one, or one the
    record shows elsewhere."""

    key: str
    label: str
    kind: CellKind
    cell: Cell
    more: bool = False


# Each field's cell kind, by its key; any other field is text.
_FIELD_KINDS: Final[Mapping[str, CellKind]] = {
    **dict.fromkeys(
        (
            "who",
            "owner",
            "set_by",
            "waits",
            "member_of",
            "reach_by",
            "referred_by",
            "merged_into",
        ),
        "who",
    ),
    **dict.fromkeys(
        (
            "firm_due",
            "asked_on",
            "expect_by",
            "target",
            "can_start",
            "changed",
            "forecast",
            "starts_on",
            "ends_on",
            *DATE_KINDS,
        ),
        "date",
    ),
    "health": "status",
    "progress": "progress",
    "waiting_work": "count",
}


@define(frozen=True, slots=True, kw_only=True)
class ListEntry:
    link: Link
    title: str
    type: RecordType
    done: bool = False
    status: Cell | None = None
    avatar: Avatar | None = None


@define(frozen=True, slots=True, kw_only=True)
class RecordList:
    """Related records, cut with a link to the rest (``more``), and the words for
    none (``empty``)."""

    key: str
    title: str
    entries: tuple[ListEntry, ...]
    more: More | None = None
    empty: str | None = None


@define(frozen=True, slots=True, kw_only=True)
class Linked:
    """A blocker or a place of an item: the record that holds the link, and what it
    links to."""

    record_id: UUID
    link: Link
    title: str


@define(frozen=True, slots=True, kw_only=True)
class OptionLine:
    """An option; ``actions`` are its Yes and No while it is Proposed."""

    id: UUID
    title: str
    status: Cell
    fallback: bool
    work_words: str | None
    actions: tuple[Action, ...] = ()


@define(frozen=True, slots=True, kw_only=True)
class TreeNode:
    """An item of a decision's tree. ``done``: nothing is left to do or decide on it."""

    id: UUID
    title: str
    type: ItemType
    parent_id: UUID | None
    status: Cell
    done: bool


@define(frozen=True, slots=True, kw_only=True)
class Tree:
    """A decision and the work under it."""

    nodes: tuple[TreeNode, ...]


@define(frozen=True, slots=True, kw_only=True)
class PickRule:
    """How many options a decision's open pick takes: ``value`` one or any, and its
    words."""

    value: Pick
    label: str


@define(frozen=True, slots=True, kw_only=True)
class Record:
    """One record. ``done`` and ``toggle`` (the write that toggles its done state,
    either way, when the reader may) draw an item's mark, ``avatar`` a party's or a
    place's, ``color`` a phase's. ``blocker_choices`` are the open items it may come
    after; ``pick`` is a decision's open pick; ``form`` is a party or a place, as its
    form edits it. ``title_picker`` edits an item's title, and ``notes`` is the field of
    its notes, which the record shows in a place of their own."""

    id: UUID
    kind: RecordKind
    type: RecordType
    title: str
    crumbs: tuple[Crumb, ...]
    status: Cell | None
    flags: tuple[Flag, ...]
    actions: tuple[Action, ...]
    fields: tuple[Field, ...]
    lists: tuple[RecordList, ...]
    history_count: int
    form: Party | Place | None = None
    title_picker: Picker | None = None
    notes: Field | None = None
    done: bool = False
    toggle: Action | None = None
    avatar: Avatar | None = None
    color: Color | None = None
    blockers: tuple[Linked, ...] = ()
    places: tuple[Linked, ...] = ()
    blocker_choices: tuple[PickerChoice, ...] = ()
    pick: PickRule | None = None
    options: tuple[OptionLine, ...] = ()
    tree: Tree | None = None


def _field(key: str, label: str, cell: Cell, *, rare: bool = False) -> Field:
    """A field. An empty one waits in the details when it is rarely used, or when no
    one sets it here."""
    return Field(
        key=key,
        label=label,
        kind=_FIELD_KINDS.get(key, "text"),
        cell=cell,
        more=not cell.text and (rare or cell.picker is None),
    )


def _set(*fields: Field) -> tuple[Field, ...]:
    """The fields that hold a value."""
    return tuple(f for f in fields if f.cell.text)


def _text(text: str | None, tone: Tone | None = None) -> Cell:
    return Cell(text=text or None, value=text or None, tone=tone)


def entry(s: Sheet, item: Item) -> ListEntry:
    return ListEntry(
        link=s.link(item),
        title=item.title,
        type=item.type,
        done=is_settled(item),
        status=state_cell(s, item),
    )


def listed(
    key: str, title: str, entries: Sequence[ListEntry], empty: str | None = None
) -> RecordList:
    """A list, whole: one is cut only where a Home list returns exactly the rest."""
    return RecordList(key=key, title=title, entries=tuple(entries), empty=empty)


def shown(*lists: RecordList) -> tuple[RecordList, ...]:
    """The lists with entries, or with words for none."""
    return tuple(x for x in lists if x.entries or x.empty)


def party_entry(s: Sheet, party: Party) -> ListEntry:
    return ListEntry(
        link=Link("party", party.id),
        title=party.name,
        type="party",
        avatar=s.party_avatar(party),
    )


def place_entry(place: Place) -> ListEntry:
    return ListEntry(
        link=Link("place", place.id),
        title=place.name,
        type="place",
        avatar=place_avatar(place),
    )


def by_project(s: Sheet, items: Iterable[Item]) -> list[RecordList]:
    """The items in one list per project, keyed by the project's id, in order."""
    found: dict[Item | None, list[Item]] = {}
    for item in s.in_order(items):
        found.setdefault(s.project(item), []).append(item)
    return [
        listed(
            key_of(project.id if project else None),
            project.title if project else "No project",
            [entry(s, i) for i in work],
        )
        for project, work in found.items()
    ]


# -- Items --------------------------------------------------------------------------


def _crumbs(s: Sheet, item: Item) -> tuple[Crumb, ...]:
    """The items above the item, from the top."""
    above = reversed(ancestors(item, s.read.items))
    return tuple(Crumb(words=a.title, link=s.link(a)) for a in above)


def _add(key: Literal["add_step", "add_decision", "add_option"], item: Item) -> Action:
    """An Add of a step of the item, of the type the key names."""
    label, kind = {
        "add_step": ("Add step", "task"),
        "add_decision": ("Add decision", "decision"),
        "add_option": ("Add option", "option"),
    }[key]
    return Action(
        key=key,
        label=label,
        target_id=item.id,
        primary=key == "add_step" and item.status in UNFINISHED_STATUSES,
        defaults={"parent_id": str(item.id), "type": kind},
    )


def _item_actions(s: Sheet, item: Item) -> tuple[Action, ...]:
    """What a person does with the item, the likeliest first."""
    found: list[Action] = []
    key = status_key(s, item)
    found += answers(item)
    if item.type == "project" and item.status in {"done", "dropped"}:
        found.append(status_action("reopen", "Reopen", item, "open", primary=True))
    if item.type == "decision" and item.status in UNFINISHED_STATUSES:
        found.append(
            Action(key="choose", label="Choose", target_id=item.id, primary=True)
        )
    if key == "your_move":
        found.append(
            Action(key="confirm", label="Confirm", target_id=item.id, primary=True)
        )
    if item.type == "decision" and item.status in SETTLED:
        found.append(Action(key="reopen_choice", label="Reopen", target_id=item.id))
    if item.waiting_on_party_id and item.status in UNFINISHED_STATUSES:
        chased: dict[str, str | None] = {"asked_on": s.today.isoformat()}
        if item.expect_by is not None and item.expect_by < s.today:
            # The day the last ask was due an answer says nothing of the new one.
            chased["expect_by"] = None
        found.append(
            Action(
                key="chased",
                label="Chased today",
                target_id=item.id,
                primary=item.type == "task"
                and "waiting_overdue" in s.read.views[item.id].flags,
                defaults=chased,
            )
        )
    if item.type == "project":
        found += [_add("add_step", item), _add("add_decision", item)]
    if item.type != "option":
        found.append(
            Action(key="links", label="Comes after and places", target_id=item.id)
        )
    if item.type == "decision":
        found.append(_add("add_option", item))
    return tuple(found)


# The dates an item's record sends behind its everyday fields, in order.
_RARE_DATES: Final[tuple[DateKind, ...]] = ("booked", "start", "started")
_FINISH: Final[DateKind] = "finish"


def _rare_fields(s: Sheet, item: Item) -> list[Field]:
    """The fields every item has that few need: its firm due, its wait, its other
    dates, and its lead time. A task's Due is its finish, and any other item's its
    target, so each sends the other one here."""
    view = s.read.views[item.id]
    # The Reply overdue flag already says an expected reply is late.
    late = passed(s, item, item.expect_by) and "waiting_overdue" not in view.flags
    after = view.starts_after
    can_start = after if after and after >= s.today else None
    task = item.type == "task"
    dates = _RARE_DATES if task else (*_RARE_DATES, _FINISH)
    return [
        _field("firm_due", "Firm due", firm_due_cell(s, item), rare=True),
        _field("set_by", SET_BY, set_by_cell(s, item), rare=True),
        _field(
            "waits",
            "Waits on",
            waiting_on_cell(s, item),
            # Open work may start to wait any day.
            rare=item.type == "project" or is_settled(item),
        ),
        _field("asked_on", "Asked", wait_day_cell(s, item, "asked_on"), rare=True),
        _field(
            "expect_by",
            "Expected",
            wait_day_cell(s, item, "expect_by", late=late),
            rare=True,
        ),
        *(
            _field(kind, DATE_LABELS[kind], own_date_cell(s, item, kind), rare=True)
            for kind in dates
        ),
        *(
            [_field("target", "Target", target_cell(s, item), rare=True)]
            if task
            else []
        ),
        _field("lead_time", "Lead time (days)", lead_time_cell(item), rare=True),
        *_set(_field("can_start", "Can start", day_cell(can_start, s.today))),
    ]


def _item_fields(
    s: Sheet, item: Item, lists: tuple[RecordList, ...]
) -> tuple[Field, ...]:
    # A list of the places names them, so no field repeats it.
    places = (
        []
        if any(x.key == "places" for x in lists)
        else [_field("places", "Places", places_cell(s, item))]
    )
    rest = [*_rare_fields(s, item), _field("changed", "Changed", changed_cell(s, item))]
    phase = _field("phase", "Phase", phase_cell(s, item))
    if item.type == "project":
        return (
            _field("owner", "Who", owner_cell(s, item)),
            phase,
            _field("priority", "Priority", priority_cell(item)),
            _field("target", "Due", target_cell(s, item)),
            _field("progress", "Progress", progress_cell(s, item)),
            _field("next", "Next", next_step_cell(s, item)),
            _field(
                "forecast",
                "Forecast",
                day_cell(s.read.views[item.id].forecast, s.today),
            ),
            _field("health", "Health", health_cell(s, item)),
            *places,
            *rest,
        )
    project = _field("project", "Project", project_cell(s, item))
    if item.type == "decision":
        answer = chose(s.words, item) if item.status in SETTLED else None
        options = _options_of(s, item)
        return (
            # The chosen option shows the answer.
            *([] if options else [_field("answer", "Chosen", _text(answer))]),
            _field(
                "outcome",
                "Outcome",
                _text(item.outcome if item.outcome != answer else None),
            ),
            _field("decided", "Decided", decided_cell(s, item)),
            _field("who", "Who", decides_cell(s, item)),
            _field("owner", "Owner", owner_cell(s, item)),
            _field("target", "Due", decide_by_cell(s, item)),
            _field("waiting_work", "Tasks waiting", waiting_work_cell(s, item)),
            project,
            phase,
            *places,
            *rest[:-1],
            # The options show both: their inputs how many to pick, a badge the fallback.
            evolve(_field("pick", "Pick", pick_cell(item)), more=True),
            evolve(
                _field("fallback", "Fallback", fallback_cell(item, options)),
                more=True,
            ),
            rest[-1],
        )
    return (
        _field("who", "Who", doer_cell(s, item)),
        _field("owner", "Owner", owner_cell(s, item)),
        _field(_FINISH, "Due", own_date_cell(s, item, _FINISH)),
        project,
        phase,
        *places,
        *rest,
    )


def _project_lists(s: Sheet, project: Item) -> tuple[RecordList, ...]:
    """A project's steps, the first few with the rest on its tasks list, then the
    people and firms and the places of its open work."""
    read = s.read
    steps = project_steps(s, project)
    work = [project, *s.live_under(project)]
    parties = {
        p.id: p
        for i in work
        for pid in (i.doer_party_id, i.waiting_on_party_id)
        if pid and (p := read.parties.get(pid)) is not None
    }
    places = {p.id: p for i in work for p in s.places_of.get(i.id, ())}
    return (
        RecordList(
            key="steps",
            title="Steps",
            entries=tuple(entry(s, i) for i in steps[:_STEPS_MAX]),
            more=More(label="See all", list="tasks", query={"project": str(project.id)})
            if len(steps) > _STEPS_MAX
            else None,
            empty="No steps",
        ),
        listed(
            "parties",
            "People and firms",
            [party_entry(s, p) for p in by_name(parties.values())],
        ),
        listed("places", "Places", [place_entry(p) for p in by_name(places.values())]),
    )


def _item_lists(s: Sheet, item: Item) -> tuple[RecordList, ...]:
    home = s.read.home
    after = [
        s.read.items[b.blocker_id]
        for b in home.blockers_on([item.id])
        if b.blocker_id in s.read.items
    ]
    blocks = [
        s.read.items[b.item_id]
        for b in home.blocked_by(item.id)
        if b.item_id in s.read.items
    ]
    places = s.places_of.get(item.id, [])
    return shown(
        *(_project_lists(s, item) if item.type == "project" else ()),
        listed("after", "Comes after", [entry(s, i) for i in after]),
        listed("blocks", "Blocks", [entry(s, i) for i in blocks]),
        listed(
            "places",
            "Places",
            [place_entry(p) for p in places]
            if item.type == "task" and len(places) > 1
            else [],
        ),
    )


def _options_of(s: Sheet, decision: Item) -> list[Item]:
    """The decision's options, none merged; none for another type."""
    return [
        o
        for o in s.read.home.children(decision.id)
        if o.type == "option" and o.status != "merged"
    ]


def _pick_rule(item: Item) -> PickRule | None:
    """An unfinished decision's pick; none once it is settled."""
    if item.type != "decision" or not item.pick:
        return None
    if item.status not in UNFINISHED_STATUSES:
        return None
    return PickRule(value=item.pick, label=PICK_LABELS[item.pick])


def _option_line(s: Sheet, decision: Item, option: Item) -> OptionLine:
    """An option. An open one has no status words, nor has one with answers: its
    pick control or its Yes and No say it."""
    actions = answers(option)
    return OptionLine(
        id=option.id,
        title=option.title,
        status=Cell() if actions or option.status == "open" else state_cell(s, option),
        fallback=decision.fallback_option_id == option.id,
        work_words=count_of(n, "task", "tasks")
        if (n := tasks_waiting_on(s.read.home, option.id))
        else None,
        actions=actions,
    )


def _decision_parts(s: Sheet, decision: Item) -> tuple[tuple[OptionLine, ...], Tree]:
    nodes = [decision, *s.read.home.descendants(decision.id)]
    return tuple(_option_line(s, decision, o) for o in _options_of(s, decision)), Tree(
        nodes=tuple(
            TreeNode(
                id=n.id,
                title=n.title,
                type=n.type,
                parent_id=n.parent_id,
                status=state_cell(s, n),
                done=is_settled(n),
            )
            for n in nodes
            if n.status != "merged"
        )
    )


def open_item_choices(
    s: Sheet, keep: Callable[[Item], bool]
) -> tuple[PickerChoice, ...]:
    """The open items that ``keep`` keeps, in Home order, as choices: each by its
    title, with its project's title."""
    return tuple(
        PickerChoice(
            value=str(i.id),
            label=i.title,
            detail=p.title if (p := s.project(i)) and p != i else None,
            kind=i.type,
        )
        for i in s.in_order(s.read.items.values())
        if not is_settled(i) and keep(i)
    )


def _blocker_choices(s: Sheet, item: Item) -> tuple[PickerChoice, ...]:
    """The open items the item may come after: not itself, not one that blocks it
    already, and not one whose link would close a loop."""
    links = [(b.item_id, b.blocker_id) for b in s.read.blockers]
    refused = looping_blockers(s.read.items, links, item.id) | {
        b for i, b in links if i == item.id
    }
    return open_item_choices(s, lambda i: i.id not in refused)


def item_record(s: Sheet, item: Item, kind: RecordKind, history: int) -> Record:
    read = s.read
    options, tree = _decision_parts(s, item) if item.type == "decision" else ((), None)
    toggle = toggle_action(s, item)
    lists = _item_lists(s, item)
    return Record(
        id=item.id,
        kind=kind,
        type=item.type,
        title=item.title,
        crumbs=_crumbs(s, item),
        status=status_cell(s, item),
        flags=s.flags(item),
        actions=_item_actions(s, item),
        fields=_item_fields(s, item, lists),
        lists=lists,
        history_count=history,
        title_picker=text_picker("title"),
        notes=_field(
            "notes",
            "Notes",
            evolve(_text(item.notes), picker=text_picker("notes", nullable=True)),
        ),
        done=is_settled(item),
        toggle=toggle,
        blockers=tuple(
            Linked(
                record_id=b.id,
                link=s.link(read.items[b.blocker_id]),
                title=read.items[b.blocker_id].title,
            )
            for b in read.blockers
            if b.item_id == item.id and b.blocker_id in read.items
        ),
        places=tuple(
            Linked(
                record_id=ip.id,
                link=Link("place", ip.place_id),
                title=read.places[ip.place_id].name,
            )
            for ip in read.item_places
            if ip.item_id == item.id
        ),
        blocker_choices=_blocker_choices(s, item),
        pick=_pick_rule(item),
        options=options,
        tree=tree,
    )


# -- Parties, places, and phases ----------------------------------------------------


def _above[R: (Party, Place)](record: R, up: Mapping[UUID, R]) -> list[R]:
    """What the record is part of, from the top."""
    return list(reversed(chain_up(record, up)[1:]))


def party_record(s: Sheet, party: Party, history: int) -> Record:
    read = s.read
    work = [
        i
        for i in open_work(read.items.values())
        if party.id in {i.doer_party_id, i.waiting_on_party_id}
    ]
    members = by_name(p for p in read.live_parties if p.member_of_id == party.id)
    person = read.names.get(party.person_id) if party.person_id else None
    return Record(
        id=party.id,
        kind="parties",
        type="party",
        title=party.name,
        crumbs=tuple(
            Crumb(words=p.name, link=Link("party", p.id))
            for p in _above(party, read.parties)
        ),
        status=None,
        flags=(),
        # A merged party is kept for its history: it changes no more and takes no work.
        actions=(
            Action(key="change", label="Change", target_id=party.id, primary=True),
            Action(
                key="add_task",
                label="Add task",
                target_id=party.id,
                defaults={"doer_party_id": str(party.id)},
            ),
        )
        if party.merged_into_id is None
        else (),
        fields=_set(
            _field("merged_into", "Merged into", party_cell(s, party.merged_into_id)),
            _field("kind", "Kind", _text(PARTY_KINDS[party.kind])),
            _field("trade", "Trade", _text(party.trade)),
            _field("other_names", "Other names", _text(", ".join(party.other_names))),
            _field("member_of", "Part of", party_cell(s, party.member_of_id)),
            _field("reach_by", "Reach by", party_cell(s, party.reach_by_id)),
            _field("referred_by", "Referred by", party_cell(s, party.referred_by_id)),
            _field("license", "License", _text(party.license)),
            _field("person", "Is one of us", _text(person)),
        ),
        lists=shown(
            *by_project(s, work),
            listed("members", "Members", [party_entry(s, p) for p in members]),
        ),
        history_count=history,
        form=party,
        avatar=s.party_avatar(party),
    )


def place_record(s: Sheet, place: Place, history: int) -> Record:
    read = s.read
    inside = by_name(p for p in read.places.values() if p.part_of_id == place.id)
    here = [
        i
        for i in open_work(read.items.values())
        if any(p.id == place.id for p in s.places_of.get(i.id, ()))
    ]
    return Record(
        id=place.id,
        kind="places",
        type="place",
        title=place.name,
        crumbs=tuple(
            Crumb(words=p.name, link=Link("place", p.id))
            for p in _above(place, read.places)
        ),
        status=None,
        flags=(),
        actions=(
            Action(key="change", label="Change", target_id=place.id, primary=True),
            Action(
                key="add_place",
                label="Add place",
                target_id=place.id,
                defaults={"part_of_id": str(place.id)},
            ),
        ),
        fields=_set(
            _field("part_of", "Part of", place_cell(s, place.part_of_id)),
            _field("other_names", "Other names", _text(", ".join(place.other_names))),
            _field("area", "Area", _text(place.area_key)),
        ),
        lists=shown(
            listed("inside", "Inside it", [place_entry(p) for p in inside]),
            *by_project(s, here),
        ),
        history_count=history,
        form=place,
        avatar=place_avatar(place),
    )


def phase_record(s: Sheet, phase: Phase, history: int) -> Record:
    projects = [p for p in of_type(s, "project") if p.phase_id == phase.id]
    now = is_now(phase, s.today)
    return Record(
        id=phase.id,
        kind="phases",
        type="phase",
        title=phase.name,
        crumbs=(),
        status=Cell(text="Now", tone="primary") if now else None,
        flags=(),
        actions=(),
        fields=_set(
            _field("starts_on", "Starts", day_cell(phase.starts_on, s.today)),
            _field("ends_on", "Ends", day_cell(phase.ends_on, s.today)),
            _field("progress", "Progress", progress_cell(s, *projects)),
        ),
        lists=(
            listed(
                "projects", "Projects", [entry(s, p) for p in projects], "No projects"
            ),
        ),
        history_count=history,
        color=phase_color(s, phase.id),
    )


def item_of(read: HomeRead, item_id: UUID, item_type: ItemType) -> Item:
    """The item of that type; NotFoundError when none has the id."""
    item = read.items.get(item_id)
    if item is None or item.type != item_type:
        raise NotFoundError(f"No such {item_type}")
    return item


async def home_record(
    uow: UnitOfWorkProtocol, reader: UUID, kind: RecordKind, record_id: UUID
) -> Record:
    """One record for the reader; NotFoundError when no record of that kind has the
    id."""
    read = await read_home(uow)
    s = Sheet(read, reader)
    words = read_words(read)
    history = len(
        word_history(words, await uow.changes.list_for_records([record_id])).entries
    )
    if kind in _ITEM_TYPES:
        return item_record(
            s, item_of(read, record_id, _ITEM_TYPES[kind]), kind, history
        )
    if kind == "parties" and (party := read.parties.get(record_id)):
        return party_record(s, party, history)
    if kind == "places" and (place := read.places.get(record_id)):
        return place_record(s, place, history)
    phase = s.phases.get(record_id)
    if kind == "phases" and phase is not None:
        return phase_record(s, phase, history)
    raise NotFoundError(f"No such record among the {kind}")
