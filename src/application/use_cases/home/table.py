"""The Home table: one row, cell, column, group, and controls shape for every list read,
and the rule that views, searches, filters, sorts, groups, and pages a list.

A list is a kind's records with a spec (``ListSpec``): its views (each a rule for the
records it holds, with its default sort and group, its columns, and its empty words),
its sorts, its group-bys, and its filters. ``run_list`` reads one request against the
spec: the view's records, those the search ``q`` finds, then those every filter keeps
(values of one filter add up; filters narrow each other). Each filter's options count
the records the other filters keep. The records sort by the active sort, records with
no value for it last, then fall into groups in the group-by's order; the page is cut
from that order. Counts cover the whole filtered set; rows are built for the page only.
A view reorders when its own sort is Order and its own grouping is the spec's
``order_group``; its rows drag while the request keeps both.
Adds show only where the new record would: none in a view that cannot hold it, nor
while a search or a filter is on.
A column is sortable when its key is a sort's key. Every word comes from the spec.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from operator import itemgetter
from typing import TYPE_CHECKING, Final, Literal, Protocol, get_args
from uuid import UUID

from attrs import define, evolve, field

from src.domain.entities.home import DateKind, ItemStatus, ItemType
from src.domain.exceptions import ValidationError
from src.domain.home_order import OrderGroup

if TYPE_CHECKING:
    from _typeshed import SupportsRichComparison

# A cell's tone, as the web's ToneBadge draws it.
type Tone = Literal["primary", "warning", "destructive", "muted"]
type AvatarTone = Literal["person_0", "person_1", "both", "firm", "agent", "place"]
type CellKind = Literal[
    "check",
    "title",
    "status",
    "who",
    "date",
    "text",
    "count",
    "progress",
    "actions",
]
# The editors a page has: a short menu, a list to search, a date, and text.
type PickerKind = Literal["choice", "search", "date", "text"]
# The /home/pickers lists a picker searches.
type PickersKey = Literal["parties", "places", "projects"]
# The writes that save a cell (``Write``).
type WriteRoute = Literal["item", "item_date", "parent", "party", "place"]
type LinkKind = Literal[
    "task", "project", "decision", "option", "party", "place", "phase", "review"
]
type Direction = Literal["ascending", "descending"]
_ListKindValues = Literal[
    "tasks", "projects", "decisions", "parties", "places", "captures", "review"
]
type ListKind = _ListKindValues
LIST_KINDS: tuple[ListKind, ...] = get_args(_ListKindValues)
type CellValue = str | int | None
# What a row, an entry, or a record is: an item's type, another record's kind, or
# an agent's write (a change) or run of writes.
type RecordType = ItemType | Literal["party", "place", "phase"]
# What a person adds on a page.
type AddType = ItemType | Literal["party", "place"]
type RowType = RecordType | Literal["capture", "change", "run"]
# The group colors the web styles: the chart tokens, then these.
_ColorValues = Literal[
    "chart-0",
    "chart-1",
    "chart-2",
    "chart-3",
    "chart-4",
    "chart-5",
    "chart-6",
    "chart-7",
    "chart-8",
    "chart-9",
    "chart-10",
    "chart-11",
    "primary",
    "warning",
    "destructive",
    "neutral",
]
type Color = _ColorValues
_CHARTS: Final[tuple[Color, ...]] = get_args(_ColorValues)[:12]
# The actions the web maps to a write or a link.
type ActionKey = Literal[
    "done",
    "reopen",
    "yes",
    "no",
    "chased",
    "choose",
    "confirm",
    "reopen_choice",
    "links",
    "file",
    "dismiss",
    "undo",
]

NEUTRAL: Final = "neutral"
# The group key of every row when a list is not grouped.
NO_GROUP: Final = "none"
# A filter value for "none of these": no doer, no phase.
NONE_VALUE: Final = "none"
DEFAULT_LIMIT: Final = 100
# The most digits a list cursor (a row's place in the list) has.
_CURSOR_DIGITS: Final = 9
MAX_LIMIT: Final = 500


def chart(n: int) -> Color:
    """The nth chart color, round again after the last."""
    return _CHARTS[n % len(_CHARTS)]


@define(frozen=True, slots=True)
class Link:
    """A record a cell or row opens; a list link (kind ``review``) names the
    ``group`` it opens unfolded."""

    kind: LinkKind
    id: UUID
    group: str | None = None


@define(frozen=True, slots=True)
class Avatar:
    initials: str
    tone: AvatarTone


@define(frozen=True, slots=True)
class Progress:
    """Work done of all, with its percent (0 to 100) and its words."""

    done: int
    total: int
    percent: int
    words: str


def progress(done: int, total: int) -> Progress:
    """Work done of all, in figures ("2/7")."""
    return Progress(
        done, total, round(100 * done / total) if total else 0, f"{done}/{total}"
    )


@define(frozen=True, slots=True)
class Choice:
    """A value a write accepts, with its words."""

    value: str | None
    label: str
    tone: Tone | None = None


@define(frozen=True, slots=True, kw_only=True)
class PickerChoice:
    """One choice: its value, words, and what helps tell it apart."""

    value: str
    label: str
    detail: str | None = None
    kind: str | None = None
    avatar: Avatar | None = None


@define(frozen=True, slots=True, kw_only=True)
class Placement(PickerChoice):
    """A group an item can be moved to; ``kind`` is the group's."""

    group: OrderGroup


@define(frozen=True, slots=True, kw_only=True)
class Write:
    """The write that saves a cell: ``item`` is PATCH /home/items/{id} with ``field``
    in its changes; ``item_date`` is PUT /home/items/{id}/dates/{date_kind};
    ``parent`` is POST /home/items/{id}/reorder into the steps of the item picked;
    ``party`` is PATCH /home/parties/{id}, and ``place`` PATCH /home/places/{id}, with
    ``field`` in its changes.
    ``also`` are the values sent with a value, and ``also_clear`` those sent with
    none, for fields that are set and cleared together."""

    route: WriteRoute
    also: Mapping[str, str | None] = field(factory=dict[str, str | None])
    also_clear: Mapping[str, str | None] = field(factory=dict[str, str | None])
    field: str | None = None
    date_kind: DateKind | None = None


@define(frozen=True, slots=True, kw_only=True)
class Picker:
    """How a cell is edited. ``choices`` come first, then those of the /home/pickers
    list ``pickers_key`` names but those in ``omits``, which the record cannot take; a
    choice of no value clears the field. ``nullable`` is whether a date or a text may be
    cleared. ``why_required`` and ``source_required``
    say what the write needs beside the value, and ``source`` is the source stored now.
    ``past`` is a date that has passed: a day typed with no year is the last such day,
    not the next. ``separator`` parts the names of a text that is a list of names.
    ``next`` is what a first value asks next, sent in the same write."""

    kind: PickerKind
    write: Write
    choices: tuple[Choice, ...] = ()
    pickers_key: PickersKey | None = None
    omits: tuple[UUID, ...] = ()
    nullable: bool = False
    why_required: bool = False
    source_required: bool = False
    source: str | None = None
    past: bool = False
    separator: str | None = None
    next: LabelledPicker | None = None


@define(frozen=True, slots=True, kw_only=True)
class LabelledPicker:
    """A picker with the label of the field it sets."""

    label: str
    picker: Picker


@define(frozen=True, slots=True, kw_only=True)
class Ask:
    """What an Add asks beside the name: the ``field`` it sets, its label, and its
    choices, or the /home/pickers list ``pickers_key`` names."""

    field: str
    label: str
    choices: tuple[Choice, ...] = ()
    pickers_key: PickersKey | None = None


@define(frozen=True, slots=True, kw_only=True)
class Add:
    """A record a person adds by its name: a new one of ``type`` with the values
    ``defaults``. ``name_label`` is the name's label. With ``ask``, the page asks for
    that too."""

    label: str
    type: AddType
    defaults: Mapping[str, str | None] = field(factory=dict[str, str | None])
    ask: Ask | None = None
    name_label: str = "Title"


@define(frozen=True, slots=True, kw_only=True)
class Action:
    """A button on a row or a record. ``key`` is from a fixed list the web maps to a
    write; ``target_id`` is what the write names; ``defaults`` are values the write
    starts from (``status``, for one that sets a status); ``expect_status`` is the
    status that write expects to find (the PATCH's ``expect``)."""

    key: ActionKey
    label: str
    target_id: UUID | None = None
    primary: bool = False
    defaults: Mapping[str, str | None] = field(factory=dict[str, str | None])
    expect_status: ItemStatus | None = None


@define(frozen=True, slots=True, kw_only=True)
class Cell:
    """One cell in words. ``value`` is the raw value a picker starts from; ``title``
    the full words where ``text`` may be cut; ``detail`` muted words after the main
    ones, with no leading separator. A cell with a ``picker`` is edited where it is
    read."""

    text: str | None = None
    value: CellValue = None
    tone: Tone | None = None
    title: str | None = None
    detail: str | None = None
    link: Link | None = None
    avatar: Avatar | None = None
    progress: Progress | None = None
    actions: tuple[Action, ...] = ()
    picker: Picker | None = None


def shown_cells(cells: Mapping[str, Cell]) -> dict[str, Cell]:
    """The cells that show anything, each with its ``title`` only where it differs
    from its text: a blank cell no one edits is left out, so a column a row has no
    cell for is blank."""
    return {
        key: evolve(c, title=None) if c.title == c.text else c
        for key, c in cells.items()
        if c != Cell()
    }


@define(frozen=True, slots=True, kw_only=True)
class Flag:
    words: str
    tone: Tone


@define(frozen=True, slots=True, kw_only=True)
class Row:
    """One record in a table. ``group_key`` names its leaf group; ``meta`` is the
    phone's second line; ``cells`` holds a cell for each column it shows anything
    in; ``toggle`` is the write that toggles its done state, either way, when the
    reader may. ``reorder_group`` is the group it is in, for a row that can be ordered
    among the list's, and ``child_reorder_group`` the group a step dropped on it joins;
    ``can_drag`` is whether it can be ordered as the list is sorted and grouped now."""

    id: UUID
    type: RowType
    ref: str | None = None
    link: Link | None = None
    group_key: str = NO_GROUP
    parent_id: UUID | None = None
    depth: int = 0
    done: bool = False
    toggle: Action | None = None
    flags: tuple[Flag, ...] = ()
    cells: Mapping[str, Cell] = field(factory=dict[str, Cell], converter=shown_cells)
    position: int | None = None
    can_drag: bool = False
    reorder_group: OrderGroup | None = None
    child_reorder_group: OrderGroup | None = None
    has_children: bool = False
    meta: str | None = None


@define(frozen=True, slots=True, kw_only=True)
class Column:
    """A table column. ``width`` None takes the rest; ``drop_rank`` orders which
    columns hide first when the table is narrow (lowest first), and None never hides;
    ``grouped`` marks a column the active grouping makes the same in every group."""

    key: str
    label: str
    kind: CellKind
    width: int | None
    min_width: int
    align: Literal["start", "end"] = "start"
    hidden: bool = False
    sortable: bool = False
    drop_rank: int | None = None
    grouped: bool = False


def col(  # ruff: ignore[too-many-parameters] (a column has these parts)
    key: str,
    label: str,
    kind: CellKind,
    width: int | None,
    min_width: int,
    drop_rank: int | None = None,
    *,
    hidden: bool = False,
    align: Literal["start", "end"] = "start",
) -> Column:
    return Column(
        key=key,
        label=label,
        kind=kind,
        width=width,
        min_width=min_width,
        align=align,
        hidden=hidden,
        drop_rank=drop_rank,
    )


@define(frozen=True, slots=True, kw_only=True)
class Group:
    """A group of rows. ``count`` covers the whole filtered set, and the groups nested
    under it; ``color`` is a token the web styles; ``adds`` is what its Add row
    adds. ``reorder_group`` is the group a row dropped on it joins."""

    key: str
    label: str
    parent_key: str | None = None
    count: int = 0
    color: Color = NEUTRAL
    meta: str | None = None
    progress: Progress | None = None
    is_now: bool = False
    folded: bool = False
    adds: tuple[Add, ...] = ()
    reorder_group: OrderGroup | None = None


@define(frozen=True, slots=True, kw_only=True)
class Empty:
    """The words of an empty list, and what it adds."""

    title: str
    adds: tuple[Add, ...] = ()


@define(frozen=True, slots=True, kw_only=True)
class View[T]:
    """A fixed view: the records it holds, its default sort and group, its columns,
    and its empty words. ``sorts`` and ``groups`` name what it offers; None offers
    every sort and group-by not kept for some views. ``adds`` is whether it holds a
    record just added."""

    key: str
    label: str
    holds: Callable[[T], bool]
    sort: str
    group: str
    columns: tuple[Column, ...]
    empty: Empty
    sorts: tuple[str, ...] | None = None
    groups: tuple[str, ...] | None = None
    adds: bool = True


@define(frozen=True, slots=True)
class Sort[T]:
    """A sort and the value it sorts by; a record with no value (None) goes last."""

    key: str
    label: str
    value: Callable[[T], SupportsRichComparison | None]
    direction: Direction = "ascending"
    only_in_views: bool = field(default=False, kw_only=True)


@define(frozen=True, slots=True, kw_only=True)
class GroupBy[T]:
    """A grouping: the group a record falls in, and the groups in order, given the
    keys the records fall in. ``keep_empty`` keeps every group it names, rows or not,
    unless a search or a filter on the grouping narrows the list. ``hides`` names the
    columns besides its own that are the same in every group."""

    key: str
    label: str
    of: Callable[[T], str]
    groups: Callable[[set[str]], Sequence[Group]]
    keep_empty: bool = False
    only_in_views: bool = False
    hides: tuple[str, ...] = ()


@define(frozen=True, slots=True)
class Option:
    value: str
    label: str
    count: int = 0


@define(frozen=True, slots=True)
class Filter[T]:
    """A filter and the options a record has for it."""

    key: str
    label: str
    values: Callable[[T], Iterable[Option]]


@define(frozen=True, slots=True, kw_only=True)
class ListSpec[T]:
    """A kind's list: its views, sorts, group-bys, and filters, how a record becomes a
    row in a group, and its search text (folded). ``order_group`` is the group-by whose
    groups hold records in their stored order; None for records with none. ``adds`` is
    what the list adds where no group shows."""

    kind: ListKind
    views: tuple[View[T], ...]
    sorts: tuple[Sort[T], ...]
    group_bys: tuple[GroupBy[T], ...]
    filters: tuple[Filter[T], ...]
    row: Callable[[T, str], Row]
    search: Callable[[T], str]
    order_group: str | None = None
    adds: tuple[Add, ...] = ()

    def view(self, key: str) -> View[T]:
        return _named(self.views, key, "view")

    def reorders(self, view: View[T]) -> bool:
        """Whether the view's records can be ordered by hand."""
        return view.sort == "order" and view.group == self.order_group


# The empty words of a list a search or a filter narrows.
NO_MATCHES: Final = Empty(title="No matches")


@define(frozen=True, slots=True, kw_only=True)
class ListParams:
    """One request to a list. ``filters`` are ``key:value`` pairs; ``cursor`` is where
    the page starts."""

    view: str | None = None
    q: str | None = None
    filters: tuple[str, ...] = ()
    sort: str | None = None
    group: str | None = None
    cursor: str | None = None
    limit: int = DEFAULT_LIMIT


@define(frozen=True, slots=True, kw_only=True)
class ViewOption:
    key: str
    label: str
    count: int | None
    sort: str
    group: str


@define(frozen=True, slots=True, kw_only=True)
class SortOption:
    key: str
    label: str
    direction: Direction


@define(frozen=True, slots=True, kw_only=True)
class GroupOption:
    key: str
    label: str


@define(frozen=True, slots=True, kw_only=True)
class FilterOptions:
    key: str
    label: str
    options: tuple[Option, ...]
    active: tuple[str, ...]


@define(frozen=True, slots=True, kw_only=True)
class Controls:
    views: tuple[ViewOption, ...]
    sorts: tuple[SortOption, ...]
    group_bys: tuple[GroupOption, ...]
    filters: tuple[FilterOptions, ...]


@define(frozen=True, slots=True, kw_only=True)
class ListRead:
    """One page of a list, with what the table needs to draw it. ``total`` counts
    the filtered set. ``reorders`` is whether the view's rows can be ordered by hand;
    ``sorted_words`` says what the request sorts or groups by when that is not the
    view's own (a grouping only in a view that reorders), else None."""

    kind: ListKind
    view: str
    q: str | None
    sort: str
    group: str
    columns: tuple[Column, ...]
    groups: tuple[Group, ...]
    rows: tuple[Row, ...]
    total: int | None
    next_cursor: str | None
    controls: Controls
    reorders: bool
    sorted_words: str | None
    empty: Empty


class _Keyed(Protocol):
    @property
    def key(self) -> str: ...


def _named[N: _Keyed](found: Iterable[N], key: str, what: str) -> N:
    for n in found:
        if n.key == key:
            return n
    raise ValidationError(f"No {what} {key!r} here")


def folded(*texts: str | None) -> str:
    """Texts as a search matches them: joined, case ignored."""
    return " ".join(t for t in texts if t).casefold()


def parse_filters(raw: Iterable[str]) -> dict[str, set[str]]:
    """``key:value`` pairs as each key's values."""
    found: dict[str, set[str]] = {}
    for pair in raw:
        key, sep, value = pair.partition(":")
        if not sep or not key or not value:
            raise ValidationError(f"A filter is key:value, not {pair!r}")
        found.setdefault(key, set()).add(value)
    return found


def _start(cursor: str | None) -> int:
    if cursor is None:
        return 0
    if not cursor.isdecimal() or len(cursor) > _CURSOR_DIGITS:
        raise ValidationError(f"No cursor {cursor!r}")
    return int(cursor)


def _sorted[T](records: Sequence[T], sort: Sort[T]) -> list[T]:
    """The records by the sort's value, those with none last, in the order given
    where values tie."""
    keyed = [(sort.value(r), r) for r in records]
    has = [(v, r) for v, r in keyed if v is not None]
    has.sort(key=itemgetter(0), reverse=sort.direction == "descending")
    return [r for _, r in has] + [r for v, r in keyed if v is None]


class _Offered(_Keyed, Protocol):
    @property
    def only_in_views(self) -> bool: ...


def _offered(names: Iterable[_Offered], allowed: tuple[str, ...] | None) -> list[str]:
    """The keys a view offers: those it names, else every one not kept for a view."""
    return [
        n.key
        for n in names
        if (n.key in allowed if allowed is not None else not n.only_in_views)
    ]


def _keeps[T](
    spec: ListSpec[T], active: Mapping[str, set[str]], skip: str | None = None
) -> Callable[[T], bool]:
    narrowing = [
        (_named(spec.filters, key, "filter"), values)
        for key, values in active.items()
        if key != skip
    ]

    def keeps(record: T) -> bool:
        return all(
            any(o.value in values for o in f.values(record)) for f, values in narrowing
        )

    return keeps


def _options[T](
    spec: ListSpec[T], records: Sequence[T], active: Mapping[str, set[str]]
) -> tuple[FilterOptions, ...]:
    """Each filter's options, each with how many records it keeps among those the
    other filters keep. An active value no record has stays, at 0; "none" goes last."""
    found: list[FilterOptions] = []
    for f in spec.filters:
        keeps = _keeps(spec, active, skip=f.key)
        counts: dict[str, Option] = {}
        for r in records:
            if keeps(r):
                for o in f.values(r):
                    was = counts.get(o.value)
                    counts[o.value] = evolve(o, count=(was.count if was else 0) + 1)
        chosen = active.get(f.key, set())
        for value in chosen - counts.keys():
            counts[value] = Option(value, value, 0)
        found.append(
            FilterOptions(
                key=f.key,
                label=f.label,
                options=tuple(
                    sorted(
                        counts.values(),
                        key=lambda o: (o.value == NONE_VALUE, folded(o.label)),
                    )
                ),
                active=tuple(sorted(chosen)),
            )
        )
    return tuple(found)


def _found[T](
    spec: ListSpec[T], view: View[T], records: Iterable[T], q: str
) -> list[T]:
    """The records the view holds that the search finds."""
    held = [r for r in records if view.holds(r)]
    return [r for r in held if folded(q) in spec.search(r)] if q else held


def matching[T](spec: ListSpec[T], records: Iterable[T], params: ListParams) -> list[T]:
    """The records of the request's view that its search finds and its filters keep,
    in the order given."""
    view = spec.view(params.view or spec.views[0].key)
    keeps = _keeps(spec, parse_filters(params.filters))
    return [
        r for r in _found(spec, view, records, (params.q or "").strip()) if keeps(r)
    ]


def _grouped[T](
    group_by: GroupBy[T], records: Sequence[T], *, narrowed: bool
) -> tuple[list[Group], list[tuple[str, T]]]:
    """The groups, each with its count (a parent's is the sum of its children's), and
    the records by group, each with its group's key. A group with no records stays when
    the grouping keeps empty ones and nothing narrows the list."""
    keyed = [(group_by.of(r), r) for r in records]
    counts: dict[str, int] = {}
    for key, _ in keyed:
        counts[key] = counts.get(key, 0) + 1
    found = group_by.groups(set(counts))
    for g in found:
        if g.parent_key is not None and g.key in counts:
            counts[g.parent_key] = counts.get(g.parent_key, 0) + counts[g.key]
    groups = [
        evolve(g, count=counts.get(g.key, 0))
        for g in found
        if g.key in counts or (group_by.keep_empty and not narrowed)
    ]
    order = {g.key: n for n, g in enumerate(groups)}
    keyed.sort(key=lambda k: order.get(k[0], len(order)))
    return groups, keyed


def _sorted_words[T](
    spec: ListSpec[T], view: View[T], sort: Sort[T], group_by: GroupBy[T]
) -> str | None:
    """What the request sorts or groups by when that is not the view's own (a grouping
    only in a view that reorders), else None."""
    if sort.key != view.sort:
        return f"Sorted by {sort.label}"
    if not spec.reorders(view) or group_by.key == view.group:
        return None
    if group_by.key == NO_GROUP:
        return "Not grouped"
    return f"Grouped by {group_by.label}"


def run_list[T](
    spec: ListSpec[T], records: Sequence[T], params: ListParams
) -> ListRead:
    """One page of the list, by the rule in the module's docstring. ``records`` come
    in the order ties fall back to."""
    view = spec.view(params.view or spec.views[0].key)
    sort = _named(spec.sorts, params.sort or view.sort, "sort")
    group_by = _named(spec.group_bys, params.group or view.group, "group")
    sorts = _offered(spec.sorts, view.sorts)
    groups_offered = _offered(spec.group_bys, view.groups)
    if sort.key not in sorts or group_by.key not in groups_offered:
        raise ValidationError(f"The {view.label} view has no such sort or group")
    active = parse_filters(params.filters)
    if not 1 <= params.limit <= MAX_LIMIT:
        raise ValidationError(f"The limit is 1 to {MAX_LIMIT}")
    start = _start(params.cursor)
    q = (params.q or "").strip()
    found = _found(spec, view, records, q)
    groups, keyed = _grouped(
        group_by,
        _sorted(list(filter(_keeps(spec, active), found)), sort),
        narrowed=bool(q) or group_by.key in active,
    )
    end = start + params.limit
    # A new record shows where it is added: in this view, and not narrowed away.
    adds = view.adds and not q and not active
    sorted_words = _sorted_words(spec, view, sort, group_by)
    drags = spec.reorders(view) and sorted_words is None
    return ListRead(
        kind=spec.kind,
        view=view.key,
        q=q or None,
        sort=sort.key,
        group=group_by.key,
        columns=tuple(
            evolve(
                c,
                sortable=c.key in sorts,
                grouped=c.key in {group_by.key, *group_by.hides},
            )
            for c in view.columns
        ),
        groups=tuple(g if adds else evolve(g, adds=()) for g in groups),
        rows=tuple(
            evolve(row, can_drag=drags and row.reorder_group is not None)
            for row in (spec.row(r, key) for key, r in keyed[start:end])
        ),
        total=len(keyed),
        next_cursor=str(end) if end < len(keyed) else None,
        controls=Controls(
            views=tuple(
                ViewOption(
                    key=v.key,
                    label=v.label,
                    count=sum(1 for r in records if v.holds(r)),
                    sort=v.sort,
                    group=v.group,
                )
                for v in spec.views
            ),
            sorts=tuple(
                SortOption(key=s.key, label=s.label, direction=s.direction)
                for s in spec.sorts
                if s.key in sorts
            ),
            group_bys=tuple(
                GroupOption(key=g.key, label=g.label)
                for g in spec.group_bys
                if g.key in groups_offered
            ),
            filters=_options(spec, found, active),
        ),
        reorders=spec.reorders(view),
        sorted_words=sorted_words,
        empty=NO_MATCHES
        if q or active
        else evolve(view.empty, adds=spec.adds if adds else ()),
    )


def ungrouped[T](label: str, adds: tuple[Add, ...] = ()) -> GroupBy[T]:
    """No grouping: every row in one group named for the view, with one Add row."""
    return GroupBy(
        key=NO_GROUP,
        label="None",
        of=lambda _r: NO_GROUP,
        groups=lambda _keys: [Group(key=NO_GROUP, label=label, adds=adds)],
        keep_empty=True,
    )


@define(frozen=True, slots=True, kw_only=True)
class More:
    """Where the rest of a cut list shows: a Home list, with its query."""

    label: str
    list: ListKind
    query: Mapping[str, str] = field(factory=dict[str, str])
