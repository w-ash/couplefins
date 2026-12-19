"""One record for its panel or page (``GET /home/{kind}/{id}``): an item, a party, a
place, or a phase, in words.

A record carries its breadcrumb (from the general to the specific, the record left
out: the items above an item; a party's or a place's chain of what it is part of), its
title, its mark (whether it is done and can be marked done, its avatar, its color), its
status and flags, the actions a person takes on it, its fields as cells, its notes, its
lists of related records, how many entries its history holds, and the raw values the
forms edit. A decision adds its pick, its options, and the tree of the work under it.

The actions are keys from a fixed list the web maps to a write: ``reopen``, ``yes``,
``no``, ``chased`` (the ask was made again today), ``choose``, ``confirm``,
``reopen_choice``, ``change``, ``dates``, ``links``, ``add_step``, ``add_decision``,
``add_option``, ``add_task``, ``add_place``, and ``history``. One action is primary:
the answer to a proposal (Yes, with No beside it), else the likeliest next step.
"""

from collections.abc import Iterable, Mapping, Sequence
from typing import Final, Literal, get_args
from uuid import UUID

from attrs import define

from src.application.use_cases.home.cells import (
    PARTY_KINDS,
    PICK_LABELS,
    Sheet,
    answers,
    changed_cell,
    day_cell,
    decide_by_cell,
    decided_cell,
    decides_cell,
    doer_cell,
    due_cell,
    firm_due_cell,
    health_cell,
    is_settled,
    next_step_cell,
    owner_cell,
    party_cell,
    passed,
    phase_cell,
    places_cell,
    priority_cell,
    progress_cell,
    project_cell,
    status_action,
    status_cell,
    target_cell,
    toggle_action,
    waiting_work_cell,
    waits_cell,
)
from src.application.use_cases.home.first_view import DATE_LABELS, chose, count_of
from src.application.use_cases.home.history import read_words, word_history
from src.application.use_cases.home.lists import (
    is_now,
    key_of,
    phase_color,
    project_steps,
    status_key,
)
from src.application.use_cases.home.reads import SETTLED, read_home
from src.application.use_cases.home.record_lists import place_avatar
from src.application.use_cases.home.table import (
    Action,
    Avatar,
    Cell,
    CellKind,
    Color,
    Flag,
    Link,
    More,
    PickerChoice,
    RecordType,
    Tone,
)
from src.domain.entities.home import (
    DATE_KINDS,
    UNFINISHED_STATUSES,
    Item,
    ItemDate,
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
_ITEM_TYPES: Final = {
    "tasks": "task",
    "projects": "project",
    "decisions": "decision",
    "options": "option",
}
# The steps a project's record shows before it links to the rest.
_STEPS_MAX: Final = 7
# The statuses of an item that is gone from the work: a link to it is broken.
_GONE: Final = frozenset({"dropped", "merged"})


@define(frozen=True, slots=True, kw_only=True)
class Crumb:
    words: str
    link: Link


@define(frozen=True, slots=True, kw_only=True)
class Field:
    """A field: its label, its cell, and the kind of cell it is, as a column's."""

    key: str
    label: str
    kind: CellKind
    cell: Cell


# Each field's cell kind, by its key; any other field is text.
_FIELD_KINDS: Final[Mapping[str, CellKind]] = {
    **dict.fromkeys(("who", "owner", "member_of", "reach_by", "referred_by"), "who"),
    **dict.fromkeys(
        (
            "due",
            "firm_due",
            "expect_by",
            "target",
            "can_start",
            "changed",
            "forecast",
            "decide_by",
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
    """An item of a decision's tree. ``done``: nothing is left to do or decide on it;
    ``gone``: dropped or merged, or under an option not chosen; ``parent_broken``: it
    is open work under a gone parent."""

    id: UUID
    title: str
    type: ItemType
    parent_id: UUID | None
    status: Cell
    done: bool
    gone: bool
    parent_broken: bool


@define(frozen=True, slots=True, kw_only=True)
class TreeBlocker:
    """A blocker link in a tree: ``resolved`` when the blocker is done, ``broken``
    when either end is gone."""

    item_id: UUID
    blocker_id: UUID
    resolved: bool
    broken: bool


@define(frozen=True, slots=True, kw_only=True)
class Tree:
    """A decision and the work under it, with the blockers among them."""

    nodes: tuple[TreeNode, ...]
    blockers: tuple[TreeBlocker, ...]


@define(frozen=True, slots=True, kw_only=True)
class PickRule:
    """How many options a decision's open pick takes: ``value`` one or any, and its
    words."""

    value: Pick
    label: str


@define(frozen=True, slots=True, kw_only=True)
class ItemForm:
    """An item's raw values, as the item and date forms edit them."""

    item: Item
    dates: tuple[ItemDate, ...]


@define(frozen=True, slots=True, kw_only=True)
class Record:
    """One record. ``done`` and ``can_complete`` (the reader may toggle its done
    state, either way, by ``toggle``) draw an item's mark, ``avatar`` a party's or a
    place's, ``color`` a phase's. ``blocker_choices`` are the open items it may come
    after; ``pick`` is a decision's open pick."""

    id: UUID
    kind: RecordKind
    type: RecordType
    title: str
    crumbs: tuple[Crumb, ...]
    status: Cell | None
    flags: tuple[Flag, ...]
    actions: tuple[Action, ...]
    fields: tuple[Field, ...]
    notes: str | None
    lists: tuple[RecordList, ...]
    history_count: int
    form: ItemForm | Party | Place | None
    done: bool = False
    can_complete: bool = False
    toggle: Action | None = None
    avatar: Avatar | None = None
    color: Color | None = None
    blockers: tuple[Linked, ...] = ()
    places: tuple[Linked, ...] = ()
    blocker_choices: tuple[PickerChoice, ...] = ()
    pick: PickRule | None = None
    options: tuple[OptionLine, ...] = ()
    tree: Tree | None = None


def _field(key: str, label: str, cell: Cell) -> Field | None:
    """A field to show: one with words, or one a person can set."""
    if not (cell.text or cell.editable):
        return None
    return Field(key=key, label=label, kind=_FIELD_KINDS.get(key, "text"), cell=cell)


def _fields(*found: Field | None) -> tuple[Field, ...]:
    return tuple(f for f in found if f is not None)


def _text(text: str | None, tone: Tone | None = None) -> Cell:
    return Cell(text=text or None, value=text or None, tone=tone)


def entry(s: Sheet, item: Item) -> ListEntry:
    return ListEntry(
        link=s.link(item),
        title=item.title,
        type=item.type,
        done=is_settled(item),
        status=status_cell(s, item),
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
    for item in sorted(items, key=lambda i: s.order.get(i.id, 0)):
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
        found.append(
            Action(
                key="chased",
                label="Chased today",
                target_id=item.id,
                primary=item.type == "task"
                and "waiting_overdue" in s.read.views[item.id].flags,
                defaults={"asked_on": s.today.isoformat()},
            )
        )
    if item.type == "project":
        found += [_add("add_step", item), _add("add_decision", item)]
    found.append(Action(key="change", label="Change", target_id=item.id))
    if item.type != "option":
        found += [
            Action(key="dates", label="Dates", target_id=item.id),
            Action(key="links", label="Comes after and places", target_id=item.id),
        ]
    if item.type == "decision":
        found.append(_add("add_option", item))
    found.append(Action(key="history", label="History", target_id=item.id))
    return tuple(found)


def _date_fields(s: Sheet, item: Item) -> list[Field | None]:
    dates = s.read.home.dates.get(item.id, {})
    found: list[Field | None] = []
    for kind in DATE_KINDS:
        d = dates.get(kind)
        if d is None or d.value is None:
            continue
        cell = day_cell(d.value, s.today, detail=d.source)
        found.append(_field(kind, DATE_LABELS[kind], cell))
    return found


def _item_fields(s: Sheet, item: Item) -> tuple[Field, ...]:
    view = s.read.views[item.id]
    places = _field("places", "Places", places_cell(s, item))
    project = _field("project", "Project", project_cell(s, item))
    phase = _field(
        "phase", "Phase", phase_cell(s.phase(item), editable=item.type == "project")
    )
    changed = _field("changed", "Changed", changed_cell(s, item))
    if item.type == "project":
        return _fields(
            _field("owner", "Who", owner_cell(s, item)),
            phase,
            _field("priority", "Priority", priority_cell(item)),
            _field("target", "Due", target_cell(s, item)),
            _field("progress", "Progress", progress_cell(s, item)),
            _field("next", "Next", next_step_cell(s, item)),
            _field("forecast", "Forecast", day_cell(view.forecast, s.today)),
            _field("health", "Health", health_cell(s, item)),
            places,
            changed,
        )
    if item.type == "decision":
        answer = chose(s.words, item) if item.status in SETTLED else None
        return _fields(
            _field("answer", "Chosen", _text(answer)),
            _field(
                "outcome",
                "Outcome",
                _text(item.outcome if item.outcome != answer else None),
            ),
            _field("decided", "Decided", decided_cell(s, item)),
            _field("who", "Who", decides_cell(s, item)),
            _field("owner", "Owner", owner_cell(s, item)),
            _field("decide_by", "Due", decide_by_cell(s, item)),
            _field("waiting_work", "Tasks waiting", waiting_work_cell(s, item)),
            _field("waits", "Waits on", waits_cell(s, item, item.doer_party_id)),
            places,
            project,
            phase,
            _field("pick", "Pick", _text(PICK_LABELS.get(item.pick or ""))),
            changed,
        )
    # The Reply overdue flag already says an expected reply is late.
    expected = (
        day_cell(
            item.expect_by,
            s.today,
            late=passed(s, item, item.expect_by)
            and "waiting_overdue" not in view.flags,
        )
        if item.expect_by
        else Cell()
    )
    can_start = (
        day_cell(view.starts_after, s.today)
        if view.starts_after and view.starts_after >= s.today
        else Cell()
    )
    return _fields(
        _field("who", "Who", doer_cell(s, item)),
        _field("owner", "Owner", owner_cell(s, item)),
        _field("due", "Due", due_cell(s, item)),
        _field("firm_due", "Firm due", firm_due_cell(s, item)),
        _field("waits", "Waits on", waits_cell(s, item, item.doer_party_id)),
        _field("expect_by", "Expected", expected),
        *_date_fields(s, item),
        _field("target", "Target", day_cell(item.target, s.today)),
        _field("can_start", "Can start", can_start),
        _field(
            "lead_time",
            "Lead time",
            _text(
                count_of(item.lead_time_days, "day", "days")
                if item.lead_time_days
                else None
            ),
        ),
        places,
        project,
        phase,
        changed,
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
            [party_entry(s, p) for p in _by_name(parties.values())],
        ),
        listed("places", "Places", [place_entry(p) for p in _by_name(places.values())]),
    )


def _by_name[R: (Party, Place)](records: Iterable[R]) -> list[R]:
    return sorted(records, key=lambda r: r.name.casefold())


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


def _decision_parts(s: Sheet, decision: Item) -> tuple[tuple[OptionLine, ...], Tree]:
    read = s.read
    options = tuple(
        OptionLine(
            id=o.id,
            title=o.title,
            status=status_cell(s, o),
            fallback=decision.fallback_option_id == o.id,
            work_words=count_of(n, "task", "tasks")
            if (n := tasks_waiting_on(read.home, o.id))
            else None,
            actions=answers(o),
        )
        for o in read.home.children(decision.id)
        if o.type == "option" and o.status != "merged"
    )
    nodes = [decision, *read.home.descendants(decision.id)]
    ids = {n.id for n in nodes}

    def gone(item: Item) -> bool:
        return item.status in _GONE or any(
            a.type == "option" and a.status == "dropped"
            for a in ancestors(item, read.items)
        )

    def parent_broken(item: Item) -> bool:
        parent = read.items.get(item.parent_id) if item.parent_id else None
        return parent is not None and gone(parent) and not is_settled(item)

    return options, Tree(
        nodes=tuple(
            TreeNode(
                id=n.id,
                title=n.title,
                type=n.type,
                parent_id=n.parent_id,
                status=status_cell(s, n),
                done=is_settled(n),
                gone=gone(n),
                parent_broken=parent_broken(n),
            )
            for n in nodes
            if n.status != "merged"
        ),
        blockers=tuple(
            TreeBlocker(
                item_id=b.item_id,
                blocker_id=b.blocker_id,
                resolved=is_settled(read.items[b.blocker_id]),
                broken=gone(read.items[b.blocker_id]) or gone(read.items[b.item_id]),
            )
            for b in read.home.blockers_on(ids)
            if b.blocker_id in ids
        ),
    )


def _blocker_choices(s: Sheet, item: Item) -> tuple[PickerChoice, ...]:
    """The open items the item may come after: not itself, not one that blocks it
    already, and not one whose link would close a loop."""
    read = s.read
    links = [(b.item_id, b.blocker_id) for b in read.blockers]
    refused = looping_blockers(read.items, links, item.id) | {
        b for i, b in links if i == item.id
    }
    return tuple(
        PickerChoice(
            value=str(i.id),
            label=i.title,
            detail=p.title if (p := s.project(i)) and p != i else None,
            kind=i.type,
        )
        for i in sorted(read.items.values(), key=lambda i: s.order.get(i.id, 0))
        if i.id not in refused and not is_settled(i)
    )


def item_record(s: Sheet, item: Item, kind: RecordKind, history: int) -> Record:
    read = s.read
    options, tree = _decision_parts(s, item) if item.type == "decision" else ((), None)
    toggle = toggle_action(s, item)
    return Record(
        id=item.id,
        kind=kind,
        type=item.type,
        title=item.title,
        crumbs=_crumbs(s, item),
        status=status_cell(s, item),
        flags=s.flags(item),
        actions=_item_actions(s, item),
        fields=_item_fields(s, item),
        notes=item.notes or None,
        lists=_item_lists(s, item),
        history_count=history,
        form=ItemForm(
            item=item, dates=tuple(read.home.dates.get(item.id, {}).values())
        ),
        done=is_settled(item),
        can_complete=toggle is not None,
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
        pick=PickRule(value=item.pick, label=PICK_LABELS[item.pick])
        if item.type == "decision" and item.pick and item.status in UNFINISHED_STATUSES
        else None,
        options=options,
        tree=tree,
    )


# -- Parties, places, and phases ----------------------------------------------------


def _chain[R: (Party, Place)](
    record: R, up: dict[UUID, R], parent: UUID | None
) -> list[R]:
    """What the record is part of, from the top."""
    chain: list[R] = []
    seen = {record.id}
    node = up.get(parent) if parent else None
    while node is not None and node.id not in seen:
        chain.append(node)
        seen.add(node.id)
        node = up.get(_parent(node))
    return list(reversed(chain))


def _parent(record: Party | Place) -> UUID:
    found = record.member_of_id if isinstance(record, Party) else record.part_of_id
    return found or record.id


def _open_work(s: Sheet) -> list[Item]:
    return [
        i
        for i in s.read.items.values()
        if i.status in UNFINISHED_STATUSES and i.type != "option"
    ]


def party_record(s: Sheet, party: Party, history: int) -> Record:
    read = s.read
    work = [
        i for i in _open_work(s) if party.id in {i.doer_party_id, i.waiting_on_party_id}
    ]
    parties = dict(read.parties)
    members = _by_name(p for p in parties.values() if p.member_of_id == party.id)
    person = read.names.get(party.person_id) if party.person_id else None
    return Record(
        id=party.id,
        kind="parties",
        type="party",
        title=party.name,
        crumbs=tuple(
            Crumb(words=p.name, link=Link("party", p.id))
            for p in _chain(party, parties, party.member_of_id)
        ),
        status=None,
        flags=(),
        actions=(
            Action(key="change", label="Change", target_id=party.id, primary=True),
            Action(
                key="add_task",
                label="Add task",
                target_id=party.id,
                defaults={"doer_party_id": str(party.id)},
            ),
            Action(key="history", label="History", target_id=party.id),
        ),
        fields=_fields(
            _field("kind", "Kind", _text(PARTY_KINDS[party.kind])),
            _field("trade", "Trade", _text(party.trade)),
            _field("other_names", "Other names", _text(", ".join(party.other_names))),
            _field("member_of", "Part of", party_cell(s, party.member_of_id)),
            _field("reach_by", "Reach by", party_cell(s, party.reach_by_id)),
            _field("referred_by", "Referred by", party_cell(s, party.referred_by_id)),
            _field("license", "License", _text(party.license)),
            _field("person", "Is one of us", _text(person)),
        ),
        notes=None,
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
    places = dict(read.places)
    inside = _by_name(p for p in places.values() if p.part_of_id == place.id)
    here = [
        i
        for i in _open_work(s)
        if any(p.id == place.id for p in s.places_of.get(i.id, ()))
    ]
    parent = places.get(place.part_of_id) if place.part_of_id else None
    return Record(
        id=place.id,
        kind="places",
        type="place",
        title=place.name,
        crumbs=tuple(
            Crumb(words=p.name, link=Link("place", p.id))
            for p in _chain(place, places, place.part_of_id)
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
            Action(key="history", label="History", target_id=place.id),
        ),
        fields=_fields(
            _field(
                "part_of",
                "Part of",
                Cell(
                    text=parent.name,
                    value=str(parent.id),
                    link=Link("place", parent.id),
                )
                if parent
                else Cell(),
            ),
            _field("other_names", "Other names", _text(", ".join(place.other_names))),
            _field("area", "Area", _text(place.area_key)),
        ),
        notes=None,
        lists=shown(
            listed("inside", "Inside it", [place_entry(p) for p in inside]),
            *by_project(s, here),
        ),
        history_count=history,
        form=place,
        avatar=place_avatar(place),
    )


def phase_record(s: Sheet, phase: Phase, history: int) -> Record:
    projects = sorted(
        (
            i
            for i in s.read.items.values()
            if i.type == "project" and i.phase_id == phase.id and i.status != "merged"
        ),
        key=lambda i: s.order.get(i.id, 0),
    )
    now = is_now(phase, s.today)
    return Record(
        id=phase.id,
        kind="phases",
        type="phase",
        title=phase.name,
        crumbs=(),
        status=Cell(text="Now", tone="primary") if now else None,
        flags=(),
        actions=(Action(key="history", label="History", target_id=phase.id),),
        fields=_fields(
            _field("starts_on", "Starts", day_cell(phase.starts_on, s.today)),
            _field("ends_on", "Ends", day_cell(phase.ends_on, s.today)),
            _field("progress", "Progress", progress_cell(s, *projects)),
        ),
        notes=None,
        lists=(
            listed(
                "projects", "Projects", [entry(s, p) for p in projects], "No projects"
            ),
        ),
        history_count=history,
        form=None,
        color=phase_color(s, phase.id),
    )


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
        item = read.items.get(record_id)
        if item is None or item.type != _ITEM_TYPES[kind]:
            raise NotFoundError(f"No such {_ITEM_TYPES[kind]}")
        return item_record(s, item, kind, history)
    if kind == "parties" and (party := read.parties.get(record_id)):
        return party_record(s, party, history)
    if kind == "places" and (place := read.places.get(record_id)):
        return place_record(s, place, history)
    phase = s.phases.get(record_id)
    if kind == "phases" and phase is not None:
        return phase_record(s, phase, history)
    raise NotFoundError(f"No such record among the {kind}")
