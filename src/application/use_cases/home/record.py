"""One record for its panel or page (``GET /home/{kind}/{id}``): an item, a party, a
place, or a phase, in words.

A record carries its breadcrumb (from the general to the specific: an item's phase,
project, and the items above it; a party's or a place's chain of what it is part of),
its title, a line that says what kind of record it is and where, its status and flags,
the actions a person takes on it, its fields as cells, its notes, its lists of related
records, how many entries its history holds, and the raw values the forms edit. A
decision adds its pick, its options, and the tree of the work under it.

The actions are keys from a fixed list the web maps to a write: ``reopen``,
``yes``, ``no``, ``chased`` (the ask was made again today), ``choose``, ``confirm``,
``reopen_choice``, ``change``, ``dates``, ``links``, ``move``, ``merge``,
``add_step``, ``add_option``, ``add_task``, ``add_place``, and ``history``.
"""

from collections.abc import Sequence
from typing import Final, Literal, get_args
from uuid import UUID

from attrs import define

from src.application.use_cases.home.cells import (
    PARTY_KINDS,
    PICK_LABELS,
    Sheet,
    changed_cell,
    day_cell,
    decide_by_cell,
    decided_cell,
    decides_cell,
    doer_cell,
    due_cell,
    firm_due_cell,
    health_cell,
    owner_cell,
    party_cell,
    passed,
    phase_cell,
    priority_cell,
    progress_cell,
    status_cell,
    target_cell,
    waiting_work_cell,
    waits_cell,
)
from src.application.use_cases.home.first_view import DATE_LABELS, count_of, dotted
from src.application.use_cases.home.history import (
    TYPE_WORDS,
    read_words,
    word_history,
)
from src.application.use_cases.home.lists import (
    is_now,
    phase_words,
    status_key,
)
from src.application.use_cases.home.reads import read_home
from src.application.use_cases.home.table import (
    Action,
    Avatar,
    Cell,
    Flag,
    Link,
    ListKind,
    More,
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
    Place,
    ancestors,
)
from src.domain.exceptions import NotFoundError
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
# The rows a record's list shows before it links to the rest.
LIST_MAX: Final = 10


@define(frozen=True, slots=True, kw_only=True)
class Crumb:
    words: str
    link: Link


@define(frozen=True, slots=True, kw_only=True)
class Field:
    key: str
    label: str
    cell: Cell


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
    """Related records, cut at ``LIST_MAX`` with a link to the rest (``more``), and
    the words for none (``empty``)."""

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
    id: UUID
    title: str
    status: Cell
    fallback: bool
    work_words: str | None
    can_answer: bool


@define(frozen=True, slots=True, kw_only=True)
class TreeNode:
    id: UUID
    title: str
    type: ItemType
    parent_id: UUID | None
    status: Cell


@define(frozen=True, slots=True, kw_only=True)
class Tree:
    """A decision and the work under it, with the blockers among them."""

    nodes: tuple[TreeNode, ...]
    blockers: tuple[tuple[UUID, UUID], ...]


@define(frozen=True, slots=True, kw_only=True)
class ItemForm:
    """An item's raw values, as the item and date forms edit them."""

    item: Item
    dates: tuple[ItemDate, ...]


@define(frozen=True, slots=True, kw_only=True)
class Record:
    id: UUID
    kind: RecordKind
    type: RecordType
    title: str
    context: str
    crumbs: tuple[Crumb, ...]
    status: Cell | None
    flags: tuple[Flag, ...]
    actions: tuple[Action, ...]
    fields: tuple[Field, ...]
    notes: str | None
    lists: tuple[RecordList, ...]
    history_count: int
    form: ItemForm | Party | Place | None
    blockers: tuple[Linked, ...] = ()
    places: tuple[Linked, ...] = ()
    pick: str | None = None
    options: tuple[OptionLine, ...] = ()
    tree: Tree | None = None


def _field(key: str, label: str, cell: Cell) -> Field | None:
    """A field to show: one with words, or one a person can set."""
    return (
        Field(key=key, label=label, cell=cell) if cell.text or cell.editable else None
    )


def _fields(*found: Field | None) -> tuple[Field, ...]:
    return tuple(f for f in found if f is not None)


def _text(text: str | None, tone: Tone | None = None) -> Cell:
    return Cell(text=text or None, value=text or None, tone=tone)


def entry(s: Sheet, item: Item) -> ListEntry:
    return ListEntry(
        link=s.link(item),
        title=item.title,
        type=item.type,
        done=item.is_resolved,
        status=status_cell(s, item),
    )


def cut(
    key: str,
    title: str,
    entries: Sequence[ListEntry],
    empty: str | None,
    more: tuple[ListKind, str, UUID] | None = None,
) -> RecordList:
    """A list, cut at ``LIST_MAX``; the rest open as the Home list ``more`` names
    (its kind, and the record its query names)."""
    rest = len(entries) - LIST_MAX
    return RecordList(
        key=key,
        title=title,
        entries=tuple(entries[:LIST_MAX]),
        more=More(
            label=f"All {len(entries)}", list=more[0], query={more[1]: str(more[2])}
        )
        if more and rest > 0
        else None,
        empty=empty,
    )


# -- Items --------------------------------------------------------------------------


def _crumbs(s: Sheet, item: Item) -> tuple[Crumb, ...]:
    """The item's phase, then the items above it, from the top."""
    above = list(reversed(ancestors(item, s.read.items)))
    phase = s.phase(item)
    return (
        *((Crumb(words=phase.name, link=Link("phase", phase.id)),) if phase else ()),
        *(Crumb(words=a.title, link=s.link(a)) for a in above),
    )


def _context(s: Sheet, item: Item) -> str:
    """What kind of item it is, and where: "Task in Roof · Move-in"."""
    project = s.project(item)
    phase = s.phase(item)
    where = (
        f"{TYPE_WORDS[item.type]} in {project.title}"
        if project and project != item
        else TYPE_WORDS[item.type]
    )
    return dotted(where, phase.name if phase else None)


def _item_actions(s: Sheet, item: Item) -> tuple[Action, ...]:
    """What a person does with the item, the likeliest first."""
    found: list[Action] = []
    key = status_key(s, item)
    if item.status == "proposed":
        found += [
            Action(key="yes", label="Say yes", target_id=item.id, primary=True),
            Action(key="no", label="Say no", target_id=item.id),
        ]
    elif item.type == "task" and item.status in {"done", "dropped"}:
        found.append(Action(key="reopen", label="Reopen", target_id=item.id))
    if item.type == "decision" and item.status in UNFINISHED_STATUSES:
        found.append(
            Action(
                key="choose", label="Record a choice", target_id=item.id, primary=True
            )
        )
    if key == "your_move":
        found.append(
            Action(key="confirm", label="Confirm", target_id=item.id, primary=True)
        )
    if item.type == "decision" and item.status in {"decided", "final"}:
        found.append(
            Action(key="reopen_choice", label="Reopen the choice", target_id=item.id)
        )
    if item.waiting_on_party_id and item.status in UNFINISHED_STATUSES:
        found.append(
            Action(
                key="chased",
                label="Chased today",
                target_id=item.id,
                defaults={"asked_on": s.today.isoformat()},
            )
        )
    found.append(Action(key="change", label="Change", target_id=item.id))
    if item.type != "option":
        found += [
            Action(key="dates", label="Dates", target_id=item.id),
            Action(key="links", label="Comes after and places", target_id=item.id),
        ]
    if item.type == "project":
        found.append(
            Action(
                key="add_step",
                label="Add a step",
                target_id=item.id,
                defaults={"parent_id": str(item.id), "type": "task"},
            )
        )
    if item.type == "decision":
        found.append(
            Action(
                key="add_option",
                label="Add an option",
                target_id=item.id,
                defaults={"parent_id": str(item.id), "type": "option"},
            )
        )
    found += [
        Action(key="move", label="Move", target_id=item.id),
        Action(key="merge", label="Merge into...", target_id=item.id),
        Action(key="history", label="History", target_id=item.id),
    ]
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
    places = s.places_of.get(item.id, [])
    common = (
        _field("places", "Places", _text(", ".join(p.name for p in places))),
        _field(
            "phase", "Phase", phase_cell(s.phase(item), editable=item.type == "project")
        ),
        _field("changed", "Last change", changed_cell(s, item)),
    )
    if item.type == "project":
        return _fields(
            _field("owner", "Owner", owner_cell(s, item)),
            _field("priority", "Priority", priority_cell(item)),
            _field("target", "Target", target_cell(s, item)),
            _field("forecast", "Forecast", day_cell(view.forecast, s.today)),
            _field("health", "Health", health_cell(s, item)),
            _field("progress", "Progress", progress_cell(s, item)),
            *common,
        )
    if item.type == "decision":
        return _fields(
            _field("who", "Who decides", decides_cell(s, item)),
            _field("owner", "Owner", owner_cell(s, item)),
            _field("decide_by", "Decide by", decide_by_cell(s, item)),
            _field(
                "decided",
                "Decided",
                decided_cell(s, item) if item.is_resolved else Cell(),
            ),
            _field("pick", "Pick", _text(PICK_LABELS.get(item.pick or ""))),
            _field("outcome", "Outcome", _text(item.outcome)),
            _field("waiting_work", "Tasks waiting", waiting_work_cell(s, item)),
            _field("waits", "Comes after", waits_cell(s, item)),
            *common,
        )
    expected = (
        day_cell(item.expect_by, s.today, late=passed(s, item, item.expect_by))
        if item.expect_by
        else Cell()
    )
    can_start = (
        day_cell(view.starts_after, s.today)
        if view.starts_after and view.starts_after >= s.today
        else Cell()
    )
    return _fields(
        _field("who", "Who does it", doer_cell(s, item)),
        _field("owner", "Owner", owner_cell(s, item)),
        _field("due", "Due", due_cell(s, item)),
        _field("firm_due", "Firm due", firm_due_cell(s, item)),
        _field("waits", "Waits on", waits_cell(s, item)),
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
        *common,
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
    found: list[RecordList] = []
    if item.type == "project":
        steps = sorted(
            (i for i in home.children(item.id) if i.status != "merged"),
            key=lambda i: s.order.get(i.id, 0),
        )
        found.append(
            cut(
                "steps",
                "Steps",
                [entry(s, i) for i in steps],
                "No steps yet.",
                ("tasks", "project", item.id),
            )
        )
    found += [
        cut("after", "Comes after", [entry(s, i) for i in after], None),
        cut("blocks", "Blocks", [entry(s, i) for i in blocks], None),
    ]
    return tuple(f for f in found if f.entries or f.empty)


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
            can_answer=o.status == "proposed",
        )
        for o in read.home.children(decision.id)
        if o.type == "option" and o.status != "merged"
    )
    nodes = [decision, *read.home.descendants(decision.id)]
    ids = {n.id for n in nodes}
    return options, Tree(
        nodes=tuple(
            TreeNode(
                id=n.id,
                title=n.title,
                type=n.type,
                parent_id=n.parent_id,
                status=status_cell(s, n),
            )
            for n in nodes
            if n.status != "merged"
        ),
        blockers=tuple(
            (b.item_id, b.blocker_id)
            for b in read.home.blockers_on(ids)
            if b.blocker_id in ids
        ),
    )


def item_record(s: Sheet, item: Item, kind: RecordKind, history: int) -> Record:
    read = s.read
    options, tree = _decision_parts(s, item) if item.type == "decision" else ((), None)
    return Record(
        id=item.id,
        kind=kind,
        type=item.type,
        title=item.title,
        context=_context(s, item),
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
        pick=PICK_LABELS.get(item.pick or ""),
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


def party_record(s: Sheet, party: Party, history: int) -> Record:
    read = s.read
    open_items = [
        i
        for i in read.items.values()
        if i.status in UNFINISHED_STATUSES and i.type != "option"
    ]
    does = sorted(
        (i for i in open_items if i.doer_party_id == party.id),
        key=lambda i: s.order.get(i.id, 0),
    )
    waits = sorted(
        (i for i in open_items if i.waiting_on_party_id == party.id),
        key=lambda i: s.order.get(i.id, 0),
    )
    parties = dict(read.parties)
    members = sorted(
        (p for p in parties.values() if p.member_of_id == party.id),
        key=lambda p: p.name.casefold(),
    )
    person = read.names.get(party.person_id) if party.person_id else None
    return Record(
        id=party.id,
        kind="parties",
        type="party",
        title=party.name,
        context=dotted(PARTY_KINDS[party.kind], party.trade),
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
                label="Add a task for them",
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
            _field("reach_by", "Reach them through", party_cell(s, party.reach_by_id)),
            _field("referred_by", "Referred by", party_cell(s, party.referred_by_id)),
            _field("license", "License", _text(party.license)),
            _field("person", "Is one of us", _text(person)),
        ),
        notes=None,
        lists=tuple(
            x
            for x in (
                cut(
                    "does",
                    "Does",
                    [entry(s, i) for i in does],
                    "No open work.",
                    ("tasks", "party", party.id),
                ),
                cut(
                    "waits",
                    "We wait on them for",
                    [entry(s, i) for i in waits],
                    None,
                    ("tasks", "party", party.id),
                ),
                cut(
                    "members",
                    "Members",
                    [
                        ListEntry(
                            link=Link("party", p.id),
                            title=p.name,
                            type="party",
                            avatar=s.party_avatar(p),
                        )
                        for p in members
                    ],
                    None,
                ),
            )
            if x.entries or x.empty
        ),
        history_count=history,
        form=party,
    )


def place_record(s: Sheet, place: Place, history: int) -> Record:
    read = s.read
    places = dict(read.places)
    inside = sorted(
        (p for p in places.values() if p.part_of_id == place.id),
        key=lambda p: p.name.casefold(),
    )
    here = sorted(
        (
            i
            for i in read.items.values()
            if i.status in UNFINISHED_STATUSES
            and any(p.id == place.id for p in s.places_of.get(i.id, ()))
        ),
        key=lambda i: s.order.get(i.id, 0),
    )
    return Record(
        id=place.id,
        kind="places",
        type="place",
        title=place.name,
        context=dotted(
            "Place",
            parent.name
            if place.part_of_id and (parent := places.get(place.part_of_id))
            else None,
        ),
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
                label="Add a place inside it",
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
                if place.part_of_id and (parent := places.get(place.part_of_id))
                else Cell(),
            ),
            _field("other_names", "Other names", _text(", ".join(place.other_names))),
        ),
        notes=None,
        lists=tuple(
            x
            for x in (
                cut(
                    "work",
                    "Work here",
                    [entry(s, i) for i in here],
                    "No open work here.",
                    ("tasks", "place", place.id),
                ),
                cut(
                    "inside",
                    "Inside it",
                    [
                        ListEntry(link=Link("place", p.id), title=p.name, type="place")
                        for p in inside
                    ],
                    None,
                ),
            )
            if x.entries or x.empty
        ),
        history_count=history,
        form=place,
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
        context=dotted("Phase", phase_words(phase, s.today)),
        crumbs=(),
        status=Cell(text="Now", tone="primary") if now else None,
        flags=(),
        actions=(Action(key="history", label="History", target_id=phase.id),),
        fields=_fields(
            _field("starts_on", "Starts", day_cell(phase.starts_on, s.today)),
            _field("ends_on", "Ends", day_cell(phase.ends_on, s.today)),
        ),
        notes=None,
        lists=(
            cut(
                "projects",
                "Projects",
                [entry(s, p) for p in projects],
                "No project is in this phase.",
                ("projects", "phase", phase.id),
            ),
        ),
        history_count=history,
        form=None,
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
