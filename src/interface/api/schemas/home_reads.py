"""Schemas for the Home reads each page makes: lists, records, Needs you,
counts, pickers, and the summary.

In a list and in Needs you, a row, cell, picker, write, or action leaves
out each field that holds its default (null, false, 0, or empty), so a phone
downloads only what a cell says; a field left out reads as its default. A cell's
``title`` comes only where it differs from its ``text``.

Every figure, word, tone, and rule comes worded from the server; the web draws it. A
list's rows share one row and cell shape; a cell says whether it can be edited, with
what choices, and which write saves it. Colors are tokens the web styles:
``chart-0`` to ``chart-11``, ``primary``, ``warning``, ``destructive``, ``neutral``.
Cell tones are ``primary``, ``warning``, ``destructive``, and ``muted``. A ``detail``
is muted words drawn after the main ones; it carries no leading separator. A
``drop_rank`` orders which columns hide first when the table is narrow (lowest
first); null never hides. An item's ``ref`` (``W-12``) is for search and agents; no
page shows it.
"""

from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.application.use_cases.home.pages import Scope
from src.application.use_cases.home.record import Record, RecordKind
from src.application.use_cases.home.table import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    ActionKey,
    AddType,
    AvatarTone,
    CellKind,
    Color,
    Direction,
    LinkKind,
    ListKind,
    ListParams,
    PickerKind,
    PickersKey,
    RecordType,
    RowType,
    Tone,
    WriteRoute,
)
from src.domain.entities.home import DateKind, ItemStatus, ItemType, Pick
from src.interface.api.schemas.home import OrderGroupBody
from src.interface.api.schemas.types import Response


class LinkOut(Response):
    """A record a cell, row, or list entry opens; a list link (kind ``review``)
    names the ``group`` it opens unfolded."""

    kind: LinkKind
    id: UUID
    group: str | None = None


class AvatarOut(Response):
    initials: str
    tone: AvatarTone


class ProgressOut(Response):
    done: int
    total: int
    percent: int
    words: str


class ChoiceOut(Response):
    """A value a write accepts, with its words."""

    value: str | None
    label: str
    tone: Tone | None


class WriteOut(Response):
    """The write that saves a cell: ``item`` is PATCH /home/items/{id} with ``field``
    in ``changes``; ``item_date`` is PUT /home/items/{id}/dates/{date_kind};
    ``parent`` is POST /home/items/{id}/reorder into the step group of the item picked;
    ``party`` is PATCH /home/parties/{id}, and ``place`` PATCH /home/places/{id}, with
    ``field`` in ``changes``.
    ``also`` are the values to send with a value, ``also_clear`` those to send with
    none."""

    route: WriteRoute
    field: str | None = None
    date_kind: DateKind | None = None
    also: dict[str, str | None] = Field(default_factory=dict[str, str | None])
    also_clear: dict[str, str | None] = Field(default_factory=dict[str, str | None])


class PickerOut(Response):
    """How a cell is edited, by one editor per ``kind``. ``choices`` come first, then
    the /home/pickers list ``pickers_key`` names but those in ``omits``, which the
    record cannot take; a choice with a null value clears the field. ``nullable`` is whether a date or a text may be cleared; ``why_required``
    and ``source_required`` say what the write needs beside the value, and ``source`` is
    the source stored now. ``past`` is a date that has passed: a day typed with no year
    is the last such day. ``separator`` parts the names of a text that is a list of
    names: the write takes the list. ``next`` is what to ask with the value, sent in the same
    write."""

    kind: PickerKind
    write: WriteOut
    choices: list[ChoiceOut] = Field(default_factory=list[ChoiceOut])
    pickers_key: PickersKey | None = None
    omits: list[UUID] = Field(default_factory=list[UUID])
    nullable: bool = False
    why_required: bool = False
    source_required: bool = False
    source: str | None = None
    past: bool = False
    separator: str | None = None
    next: LabelledPickerOut | None = None


class LabelledPickerOut(Response):
    label: str
    picker: PickerOut


class AskOut(Response):
    """What an Add asks beside the name: the ``field`` it sets, and its ``choices``, or
    those of the /home/pickers list ``pickers_key`` names."""

    field: str
    label: str
    choices: list[ChoiceOut] = Field(default_factory=list[ChoiceOut])
    pickers_key: PickersKey | None = None


class AddOut(Response):
    """A record a person adds by its name: an item by POST /home/items, a ``party`` by
    POST /home/parties, a ``place`` by POST /home/places, with the values ``defaults``.
    ``name_label`` is the name's label. With ``ask``, the page asks for that too."""

    label: str
    type: AddType
    name_label: str
    defaults: dict[str, str | None] = Field(default_factory=dict[str, str | None])
    ask: AskOut | None = None


class ActionOut(Response):
    """A button: ``key`` is from a fixed list the web maps to a write, on
    ``target_id``, starting from ``defaults``."""

    key: ActionKey
    label: str
    target_id: UUID | None = None
    primary: bool = False
    defaults: dict[str, str | None] = Field(default_factory=dict[str, str | None])
    expect_status: ItemStatus | None = None


class CellOut(Response):
    """One cell in words. ``value`` is the raw value a picker starts from;
    ``progress`` is a progress cell's bar; ``title`` the full words where ``text`` may
    be cut. A cell with a ``picker`` is edited where it is read."""

    text: str | None = None
    value: str | int | None = None
    tone: Tone | None = None
    title: str | None = None
    detail: str | None = None
    link: LinkOut | None = None
    avatar: AvatarOut | None = None
    progress: ProgressOut | None = None
    actions: list[ActionOut] = Field(default_factory=list[ActionOut])
    picker: PickerOut | None = None


class FlagOut(Response):
    words: str
    tone: Tone


class RowOut(Response):
    """One record in a table; ``cells`` by column key; ``group_key`` names its leaf
    group; ``meta`` is the phone's second line; ``toggle`` is the write that toggles
    its done state, either way (done, or back to open), when the reader may.
    ``can_drag`` is whether the row can be ordered as the list reads now,
    ``reorder_group`` the group it is in, and ``child_reorder_group`` the group a step
    dropped on it joins."""

    id: UUID
    ref: str | None = None
    type: RowType
    link: LinkOut | None = None
    group_key: str
    parent_id: UUID | None = None
    depth: int = 0
    done: bool = False
    toggle: ActionOut | None = None
    flags: list[FlagOut] = Field(default_factory=list[FlagOut])
    cells: dict[str, CellOut] = Field(default_factory=dict[str, CellOut])
    position: int | None = None
    can_drag: bool = False
    reorder_group: OrderGroupBody | None = None
    child_reorder_group: OrderGroupBody | None = None
    has_children: bool = False
    meta: str | None = None


class ColumnOut(Response):
    """A column; ``width`` null takes the rest; ``grouped`` marks a column the
    active grouping makes the same in every group."""

    key: str
    label: str
    kind: CellKind
    width: int | None
    min_width: int
    align: Literal["start", "end"]
    hidden: bool
    sortable: bool
    drop_rank: int | None
    grouped: bool


class GroupOut(Response):
    """A group of rows: ``count`` covers the whole filtered set (a page of the Agent
    changes, there); ``parent_key`` nests it under another; ``adds`` is
    what its Add row adds; ``reorder_group`` is the group a row
    dropped on it joins."""

    key: str
    label: str
    parent_key: str | None
    count: int
    color: Color
    meta: str | None
    progress: ProgressOut | None
    is_now: bool
    folded: bool
    adds: list[AddOut]
    reorder_group: OrderGroupBody | None


class EmptyOut(Response):
    title: str
    adds: list[AddOut]


class ViewOut(Response):
    """A fixed view with its count (null where not counted) and its own sort and
    group."""

    key: str
    label: str
    count: int | None
    sort: str
    group: str


class SortOut(Response):
    key: str
    label: str
    direction: Direction


class GroupByOut(Response):
    key: str
    label: str


class FilterOptionOut(Response):
    value: str
    label: str
    count: int


class FilterOut(Response):
    key: str
    label: str
    options: list[FilterOptionOut]
    active: list[str]


class ControlsOut(Response):
    views: list[ViewOut]
    sorts: list[SortOut]
    group_bys: list[GroupByOut]
    filters: list[FilterOut]


class ListResponse(Response):
    """One page of a Home list: the active view, sort, group, and search echoed,
    the columns, every group, the page's rows in group order, the filtered total
    (null for the Agent changes), and the cursor of the next page. ``reorders`` is
    whether the view's rows can be ordered by hand, and ``sorted_words`` what the
    request sorts or groups by instead of the view's own."""

    kind: ListKind
    view: str
    q: str | None
    sort: str
    group: str
    columns: list[ColumnOut]
    groups: list[GroupOut]
    rows: list[RowOut]
    total: int | None
    next_cursor: str | None
    controls: ControlsOut
    reorders: bool
    sorted_words: str | None
    empty: EmptyOut


class MoreOut(Response):
    """Where the rest of a cut list shows: a Home list, with its query."""

    label: str
    list: ListKind
    query: dict[str, str]


class SectionOut(Response):
    key: Literal["to_do", "to_decide", "captures_to_file", "agent_changes"]
    title: str
    count: int
    rows: list[RowOut]
    color: Color
    meta: str | None
    more: MoreOut | None


class NeedsYouResponse(Response):
    """Needs you: the import line, one set of columns, and the sections with rows,
    in order."""

    imported: str | None
    q: str | None
    columns: list[ColumnOut]
    sections: list[SectionOut]
    empty: EmptyOut


class PageCountOut(Response):
    page: Literal[
        "needs_you",
        "projects",
        "tasks",
        "decisions",
        "people",
        "places",
        "captures",
        "review",
    ]
    count: int | None
    attention: bool


class PickerChoiceOut(Response):
    value: str
    label: str
    detail: str | None
    kind: str | None
    avatar: AvatarOut | None


class PlacementOut(PickerChoiceOut):
    """A group an item can be moved to: the body a reorder takes."""

    group: OrderGroupBody


class PickersResponse(Response):
    """``items``: the open items that are not options, in Home order. ``placements``:
    each phase and priority (kind ``project``), and each open project (kind ``step``),
    the groups a project or a step can be moved to."""

    parties: list[PickerChoiceOut]
    places: list[PickerChoiceOut]
    projects: list[PickerChoiceOut]
    items: list[PickerChoiceOut]
    placements: list[PlacementOut]


# -- Records ------------------------------------------------------------------------


class CrumbOut(Response):
    words: str
    link: LinkOut


class FieldOut(Response):
    """A field: its label, its cell, and ``kind``, the kind of cell it is, as a
    column's. ``more`` marks one that waits behind "Show details"."""

    key: str
    label: str
    kind: CellKind
    cell: CellOut
    more: bool


class ListEntryOut(Response):
    link: LinkOut
    title: str
    type: RecordType
    done: bool
    status: CellOut | None
    avatar: AvatarOut | None


class RecordListOut(Response):
    """A list with no title goes on with the one before it."""

    key: str
    title: str | None
    entries: list[ListEntryOut]
    more: MoreOut | None
    empty: str | None
    adds: list[AddOut]


class LinkedOut(Response):
    """A blocker or a place of an item: ``record_id`` is the blocker record (to end
    it) or the item's place record; ``link`` opens what it links to."""

    record_id: UUID
    link: LinkOut
    title: str


class OptionOut(Response):
    """An option; ``actions`` are its Yes and No while it is Proposed, else empty."""

    id: UUID
    title: str
    status: CellOut
    fallback: bool
    work_words: str | None
    actions: list[ActionOut]


class TreeNodeOut(Response):
    """An item of a decision's tree. ``done``: nothing is left to do or decide on it."""

    id: UUID
    title: str
    type: ItemType
    parent_id: UUID | None
    status: CellOut
    done: bool


class PickOut(Response):
    """A decision's open pick: ``value`` how many options it takes, and its words."""

    value: Pick
    label: str


class TreeOut(BaseModel):
    nodes: list[TreeNodeOut]


class RecordResponse(BaseModel):
    """One record for its panel or page (``record.Record``): ``done`` and ``toggle``
    draw an item's mark (``toggle``: the write that toggles its done state, either
    way, when the reader may), ``avatar`` a party's or a
    place's, ``color`` a phase's; ``title_picker`` edits the title, and
    ``notes`` is the field of an item's notes; ``blockers`` and ``places`` an item's links, with the record ids LinksForm
    ends; ``blocker_choices`` the open items it may come after; ``pick`` a decision's
    open pick, null when none is open, and ``option_adds`` what its options add."""

    id: UUID
    kind: RecordKind
    type: RecordType
    title: str
    title_picker: PickerOut | None
    done: bool
    toggle: ActionOut | None
    avatar: AvatarOut | None
    color: Color | None
    crumbs: list[CrumbOut]
    status: CellOut | None
    flags: list[FlagOut]
    actions: list[ActionOut]
    fields: list[FieldOut]
    notes: FieldOut | None
    lists: list[RecordListOut]
    history_count: int
    blockers: list[LinkedOut]
    places: list[LinkedOut]
    blocker_choices: list[PickerChoiceOut]
    pick: PickOut | None
    options: list[OptionOut]
    option_adds: list[AddOut]
    tree: TreeOut | None

    @classmethod
    def of(cls, record: Record) -> Self:
        tree = record.tree
        return cls(
            id=record.id,
            kind=record.kind,
            type=record.type,
            title=record.title,
            title_picker=PickerOut.model_validate(record.title_picker)
            if record.title_picker
            else None,
            done=record.done,
            toggle=ActionOut.model_validate(record.toggle) if record.toggle else None,
            avatar=AvatarOut.model_validate(record.avatar) if record.avatar else None,
            color=record.color,
            crumbs=[CrumbOut.model_validate(c) for c in record.crumbs],
            status=CellOut.model_validate(record.status) if record.status else None,
            flags=[FlagOut.model_validate(f) for f in record.flags],
            actions=[ActionOut.model_validate(a) for a in record.actions],
            fields=[FieldOut.model_validate(f) for f in record.fields],
            notes=FieldOut.model_validate(record.notes) if record.notes else None,
            lists=[RecordListOut.model_validate(x) for x in record.lists],
            history_count=record.history_count,
            blockers=[LinkedOut.model_validate(b) for b in record.blockers],
            places=[LinkedOut.model_validate(p) for p in record.places],
            blocker_choices=[
                PickerChoiceOut.model_validate(c) for c in record.blocker_choices
            ],
            pick=PickOut.model_validate(record.pick) if record.pick else None,
            options=[OptionOut.model_validate(o) for o in record.options],
            option_adds=[AddOut.model_validate(a) for a in record.option_adds],
            tree=TreeOut(nodes=[TreeNodeOut.model_validate(n) for n in tree.nodes])
            if tree
            else None,
        )


class ListQuery(BaseModel):
    """The query of a Home list: a view, a search, filters (each ``key:value``, the
    key repeated for more values), a sort, a group, a page (``cursor`` and
    ``limit``), and what the list is the work of: a project, party, place, or
    decision for tasks, a phase for projects. A parameter it does not name is
    refused."""

    model_config = ConfigDict(extra="forbid")

    view: str | None = None
    q: str | None = Field(default=None, max_length=200)
    filter: list[str] = Field(default_factory=list[str])
    sort: str | None = None
    group: str | None = None
    cursor: str | None = None
    limit: int = Field(default=DEFAULT_LIMIT, ge=1, le=MAX_LIMIT)
    project: UUID | None = None
    party: UUID | None = None
    place: UUID | None = None
    decision: UUID | None = None
    phase: UUID | None = None

    def params(self) -> ListParams:
        return ListParams(
            view=self.view,
            q=self.q,
            filters=tuple(self.filter),
            sort=self.sort,
            group=self.group,
            cursor=self.cursor,
            limit=self.limit,
        )

    def scope(self) -> Scope:
        return Scope(
            project=self.project,
            party=self.party,
            place=self.place,
            decision=self.decision,
            phase=self.phase,
        )
