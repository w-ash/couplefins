"""Schemas for ``/api/v1/work``: the Work pages. No ref appears in a response."""

from datetime import date, datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from src.application.use_cases.work.first_view import (
    FinishedLine,
    FirstView,
    HandledCapture,
    Line,
    OthersCaptures,
    ProjectGroup,
    ProjectLine,
    ProjectPage,
    Settlement,
    decider,
    settlements,
)
from src.application.use_cases.work.held import AgentWrite
from src.application.use_cases.work.notices import NewItem
from src.application.use_cases.work.reads import HeldChange, TrackerRead, held_by_item
from src.application.use_cases.work.yes_to_all import AgentWaiting
from src.domain.entities.work import (
    POSITION_MAX,
    DateKind,
    ItemStatus,
    ItemType,
    PartyKind,
    Pick,
    Priority,
    SettledOutcome,
    SharedWith,
    WorkItem,
)
from src.interface.api.schemas.tracker_export import ChangeFields
from src.interface.api.schemas.types import Response


class PriorityStepIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    item_ids: list[UUID] = []


class CreatePriorityListRequest(BaseModel):
    steps: list[PriorityStepIn] = Field(min_length=1, max_length=30)


class PriorityStepResponse(Response):
    position: int
    text: str
    item_ids: list[UUID]


class PriorityListResponse(Response):
    id: UUID
    writer_person_id: UUID
    written_at: datetime
    steps: list[PriorityStepResponse]


# --- Reads ---------------------------------------------------------------


class ItemDateResponse(Response):
    kind: DateKind
    value: date | None
    source: str
    confirmed_on: date | None


class WorkItemResponse(BaseModel):
    """An item with its computed state. The ref is left out: pages never show it."""

    id: UUID
    type: ItemType
    title: str
    parent_id: UUID | None
    status: ItemStatus
    state: str
    # Nothing is left to do or decide on it; an item not resolved is open.
    resolved: bool
    # The flags in words: the date that passed and the next step.
    flag: str | None
    # Its ask in words, "Waits on <party>, asked <date>".
    ask: str | None
    # A decision's decider in words: who decides it, or who decided it.
    decider: str | None
    # The people who settled a decided or final decision since it was last open.
    settled_by: list[UUID]
    health: str | None
    forecast: date | None
    undated: int
    decide_by: date | None
    starts_after: date | None
    # The first recorded start and finish, to show a moved date against.
    baseline_start: date | None
    baseline_finish: date | None
    owner_person_id: UUID | None
    doer_party_id: UUID | None
    waiting_on_party_id: UUID | None
    asked_on: date | None
    expect_by: date | None
    target: date | None
    firm_due: date | None
    firm_due_set_by_party_id: UUID | None
    miss_cost: str | None
    lead_time_days: int | None
    area_key: str | None
    # The area it falls in: its own, its places', or its parent's.
    area: str | None
    shared_with: SharedWith | None
    notes: str
    pick: Pick | None
    decided_by: str | None
    outcome: str | None
    fallback_option_id: UUID | None
    merged_into_id: UUID | None
    dates: list[ItemDateResponse]
    blocker_ids: list[UUID]
    place_ids: list[UUID]
    # Changes held on it, newest first, each with its field's value now.
    held: list[HeldChangeResponse]
    created_at: datetime

    @classmethod
    def build(
        cls,
        read: TrackerRead,
        item: WorkItem,
        held: list[HeldChange],
        settled: Settlement | None,
    ) -> WorkItemResponse:
        view = read.views[item.id]
        return cls(
            id=item.id,
            type=item.type,
            title=item.title,
            parent_id=item.parent_id,
            status=item.status,
            state=view.state,
            resolved=item.is_resolved,
            flag=view.note,
            ask=read.tracker.ask(item, read.now.date()),
            decider=decider(read, item, settled) if item.type == "decision" else None,
            settled_by=list(settled.settled_by) if settled else [],
            health=view.health,
            forecast=view.forecast,
            undated=view.undated,
            decide_by=view.decide_by,
            starts_after=view.starts_after,
            baseline_start=read.baselines.get(item.id, {}).get("start"),
            baseline_finish=read.baselines.get(item.id, {}).get("finish"),
            owner_person_id=item.owner_person_id,
            doer_party_id=item.doer_party_id,
            waiting_on_party_id=item.waiting_on_party_id,
            asked_on=item.asked_on,
            expect_by=item.expect_by,
            target=item.target,
            firm_due=item.firm_due,
            firm_due_set_by_party_id=item.firm_due_set_by_party_id,
            miss_cost=item.miss_cost,
            lead_time_days=item.lead_time_days,
            area_key=item.area_key,
            area=read.areas.get(item.id),
            shared_with=item.shared_with,
            notes=item.notes,
            pick=item.pick,
            decided_by=item.decided_by,
            outcome=item.outcome,
            fallback_option_id=item.fallback_option_id,
            merged_into_id=item.merged_into_id,
            dates=[
                ItemDateResponse.model_validate(d)
                for d in read.tracker.dates.get(item.id, {}).values()
            ],
            blocker_ids=[x.blocker_id for x in read.links if x.item_id == item.id],
            place_ids=[p.place_id for p in read.item_places if p.item_id == item.id],
            held=[HeldChangeResponse.of(h) for h in held],
            created_at=item.created_at,
        )


class PartyResponse(Response):
    id: UUID
    name: str
    kind: PartyKind
    other_names: list[str]
    member_of_id: UUID | None
    reach_by_id: UUID | None
    trade: str | None
    license: str | None
    referred_by_id: UUID | None
    person_id: UUID | None


class PlaceResponse(Response):
    id: UUID
    name: str
    other_names: list[str]
    part_of_id: UUID | None
    area_key: str | None


class WorkLinkResponse(Response):
    id: UUID
    item_id: UUID
    blocker_id: UUID


class TrackerResponse(BaseModel):
    """Every current record with its computed state, as of ``as_of``."""

    as_of: datetime
    items: list[WorkItemResponse]
    links: list[WorkLinkResponse]
    parties: list[PartyResponse]
    places: list[PlaceResponse]

    @classmethod
    def from_read(cls, read: TrackerRead) -> TrackerResponse:
        held = held_by_item(read)
        settled = settlements(read.changes)
        return cls(
            as_of=read.now,
            items=[
                WorkItemResponse.build(read, i, held.get(i.id, []), settled.get(i.id))
                for i in read.items.values()
            ],
            links=[WorkLinkResponse.model_validate(x) for x in read.links],
            parties=[PartyResponse.model_validate(p) for p in read.parties.values()],
            places=[PlaceResponse.model_validate(p) for p in read.places.values()],
        )


class ChangeResponse(ChangeFields):
    settled_by_person_id: UUID | None
    settled_at: datetime | None
    settled_outcome: SettledOutcome | None


class HeldChangeResponse(ChangeResponse):
    """A held change with the value its field holds now: ``old_value`` is the value
    when the agent wrote, ``value_read`` the one it read, ``for_person_id`` who
    settles it."""

    current_value: str | None

    @classmethod
    def of(cls, held: HeldChange) -> HeldChangeResponse:
        change = ChangeResponse.model_validate(held.change).model_dump()
        return cls.model_validate({**change, "current_value": held.current})


# --- Writes: every one says why ------------------------------------------


class _Why(BaseModel):
    why: str = Field(min_length=1, max_length=1000)


class ItemFields(BaseModel):
    """Fields a form may set; only those sent change."""

    title: str | None = Field(default=None, min_length=1, max_length=300)
    status: ItemStatus | None = None
    owner_person_id: UUID | None = None
    doer_party_id: UUID | None = None
    waiting_on_party_id: UUID | None = None
    asked_on: date | None = None
    expect_by: date | None = None
    target: date | None = None
    firm_due: date | None = None
    firm_due_set_by_party_id: UUID | None = None
    miss_cost: str | None = None
    lead_time_days: int | None = Field(default=None, ge=0)
    area_key: str | None = None
    shared_with: SharedWith | None = None
    notes: str | None = None
    pick: Pick | None = None
    decided_by: str | None = None
    outcome: str | None = None
    fallback_option_id: UUID | None = None
    phase_id: UUID | None = None
    priority: Priority | None = None
    position: int | None = Field(default=None, ge=0, le=POSITION_MAX)


class CreateItemRequest(_Why):
    type: ItemType
    title: str = Field(min_length=1, max_length=300)
    parent_id: UUID | None = None
    status: ItemStatus = "open"
    fields: ItemFields = ItemFields()


class UpdateItemRequest(_Why):
    changes: ItemFields
    # The value the person read for each field, kept beside the change.
    expect: dict[str, str | None] = {}


class MoveItemRequest(_Why):
    type: ItemType
    parent_id: UUID | None = None
    pick: Pick | None = None


class MergeItemRequest(_Why):
    into_id: UUID


class AddLinkRequest(_Why):
    blocker_id: UUID


class SetDateRequest(_Why):
    value: date | None
    source: str = Field(min_length=1, max_length=500)
    confirmed_on: date | None = None


class ItemPlaceRequest(_Why):
    place_id: UUID


class ChooseRequest(_Why):
    option_ids: list[UUID] = []
    outcome: str | None = None


class PartyFields(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    kind: PartyKind | None = None
    other_names: list[str] | None = None
    member_of_id: UUID | None = None
    reach_by_id: UUID | None = None
    trade: str | None = None
    license: str | None = None
    referred_by_id: UUID | None = None
    person_id: UUID | None = None


class CreatePartyRequest(_Why):
    name: str = Field(min_length=1, max_length=200)
    kind: PartyKind
    fields: PartyFields = PartyFields()


class UpdatePartyRequest(_Why):
    changes: PartyFields


class PlaceFields(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    other_names: list[str] | None = None
    part_of_id: UUID | None = None
    area_key: str | None = None


class CreatePlaceRequest(_Why):
    name: str = Field(min_length=1, max_length=200)
    fields: PlaceFields = PlaceFields()


class UpdatePlaceRequest(_Why):
    changes: PlaceFields


class SettleRequest(BaseModel):
    apply: bool


class MovedResponse(Response):
    """A field an agent set that holds another value now."""

    field: str
    agent_value: str | None
    current_value: str | None


class AgentChangeResponse(BaseModel):
    """One agent write to an item, which its reviewer sees as one change: ``changes``
    are its field changes (undo names the first), ``made`` says it made the item, and
    ``moved`` names what changed since. Undo is offered only when nothing moved."""

    id: UUID
    made: bool
    changes: list[ChangeResponse]
    moved: list[MovedResponse]

    @classmethod
    def of(cls, write: AgentWrite) -> AgentChangeResponse:
        return cls(
            id=write.changes[0].id,
            made=write.made,
            changes=[ChangeResponse.model_validate(c) for c in write.changes],
            moved=[MovedResponse.model_validate(m) for m in write.moved],
        )


class UndoResponse(BaseModel):
    """``undone`` False: something the agent set changed since, so nothing was written."""

    undone: bool


# --- The first view ------------------------------------------------------


class LineItem(BaseModel):
    """An item a line names, with what the page needs to link to it."""

    id: UUID
    type: ItemType
    title: str
    project_id: UUID | None

    @classmethod
    def of(cls, item: WorkItem, project: WorkItem | None) -> LineItem:
        return cls(
            id=item.id,
            type=item.type,
            title=item.title,
            project_id=project.id if project else None,
        )


class FirstViewLine(LineItem):
    """One line, worded on the server: see ``first_view.Line``. ``status`` is what a
    Done on the line replaces."""

    status: ItemStatus
    meta: str
    late: bool
    badge: str | None
    waits: str | None
    after: LineItem | None
    asked: str | None
    flag: str | None
    status_note: str | None
    can_mark_done: bool
    can_answer: bool

    @classmethod
    def from_domain(cls, line: Line) -> FirstViewLine:
        return cls(
            id=line.item.id,
            type=line.item.type,
            title=line.item.title,
            project_id=line.project.id if line.project else None,
            status=line.item.status,
            meta=line.meta,
            late=line.late,
            badge=line.badge,
            waits=line.waits,
            after=LineItem.of(line.after, line.after_project) if line.after else None,
            asked=line.asked,
            flag=line.flag,
            status_note=line.status_note,
            can_mark_done=line.can_mark_done,
            can_answer=line.can_answer,
        )


class FirstViewProject(BaseModel):
    """An open project: status and forecast in words, and its tasks done of all.
    ``progress`` is null, and the page shows no bar, until a task is done."""

    id: UUID
    title: str
    meta: str
    late: bool
    done: int
    total: int
    progress: str | None
    flag: str | None

    @classmethod
    def from_domain(cls, line: ProjectLine) -> FirstViewProject:
        return cls(
            id=line.project.id,
            title=line.project.title,
            meta=line.meta,
            late=line.late,
            done=line.done,
            total=line.total,
            progress=line.progress,
            flag=line.flag,
        )


class FinishedProject(BaseModel):
    """A Done project: when it was closed, if known, and what it holds, in words."""

    id: UUID
    title: str
    meta: str

    @classmethod
    def from_domain(cls, line: FinishedLine) -> FinishedProject:
        return cls(id=line.project.id, title=line.project.title, meta=line.meta)


class FirstViewProjectGroup(BaseModel):
    """One step of the priority list with its projects, then "Other projects"; no
    heading when there is no list."""

    heading: str | None
    projects: list[FirstViewProject]

    @classmethod
    def from_domain(cls, group: ProjectGroup) -> FirstViewProjectGroup:
        return cls(
            heading=group.heading,
            projects=[FirstViewProject.from_domain(p) for p in group.projects],
        )


class CaptureOut(Response):
    id: UUID
    text: str
    captured_at: datetime


class OthersCapturesOut(BaseModel):
    """The other person's open captures behind one line; ``whose`` marks each."""

    line: str
    whose: str
    captures: list[CaptureOut]

    @classmethod
    def from_domain(cls, others: OthersCaptures) -> OthersCapturesOut:
        return cls(
            line=others.line,
            whose=others.whose,
            captures=[CaptureOut.model_validate(c) for c in others.captures],
        )


class HandledCaptureOut(BaseModel):
    """A capture one person filed or dismissed for the other, with what was done in
    words; Undo sends ``change_id`` to the change's undo."""

    id: UUID
    text: str
    change_id: UUID
    words: str

    @classmethod
    def from_domain(cls, handled: HandledCapture) -> HandledCaptureOut:
        return cls(
            id=handled.capture.id,
            text=handled.capture.text,
            change_id=handled.change.id,
            words=handled.words,
        )


class FileCaptureRequest(BaseModel):
    """File onto an existing item (``item_id``), or as a new item (``title``, with its
    ``type`` and ``parent_id``): one or the other."""

    item_id: UUID | None = None
    type: ItemType = "task"
    title: str | None = Field(default=None, min_length=1, max_length=300)
    parent_id: UUID | None = None
    why: str = Field(default="Filed a capture", min_length=1)

    @model_validator(mode="after")
    def _one_target(self) -> Self:
        if (self.item_id is None) == (self.title is None):
            raise ValueError("Give an item to file onto, or a new item's title")
        return self

    @property
    def onto(self) -> UUID | NewItem:
        if self.item_id is not None:
            return self.item_id
        return NewItem(self.type, self.title or "", self.parent_id)


class DismissCaptureRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


class FirstViewResponse(BaseModel):
    """The first view, in the order the page shows it (``first_view``'s rule)."""

    as_of: datetime
    needs_you: list[FirstViewLine]
    to_decide: list[FirstViewLine]
    ours_to_decide: list[FirstViewLine]
    blocked_decisions: str | None
    priority_list: PriorityListResponse | None
    priority_note: str
    projects: list[FirstViewProjectGroup]
    waiting: list[FirstViewLine]
    firm_dues: list[FirstViewLine]
    # Done projects, newest closed first.
    finished: list[FinishedProject]
    none_recorded: str | None
    imported: str | None
    held: int
    agent_changes: int
    captures: list[CaptureOut]
    others_captures: OthersCapturesOut | None
    handled_captures: list[HandledCaptureOut]

    @classmethod
    def from_domain(cls, view: FirstView) -> FirstViewResponse:
        def lines(found: tuple[Line, ...]) -> list[FirstViewLine]:
            return [FirstViewLine.from_domain(x) for x in found]

        return cls(
            as_of=view.as_of,
            needs_you=lines(view.needs_you),
            to_decide=lines(view.to_decide),
            ours_to_decide=lines(view.ours_to_decide),
            blocked_decisions=view.blocked_decisions,
            priority_list=(
                PriorityListResponse.model_validate(view.priority_list)
                if view.priority_list
                else None
            ),
            priority_note=view.priority_note,
            projects=[FirstViewProjectGroup.from_domain(g) for g in view.projects],
            waiting=lines(view.waiting),
            firm_dues=lines(view.firm_dues),
            finished=[FinishedProject.from_domain(f) for f in view.finished],
            none_recorded=view.none_recorded,
            imported=view.imported,
            held=view.held,
            agent_changes=view.agent_changes,
            captures=[CaptureOut.model_validate(c) for c in view.captures],
            others_captures=(
                OthersCapturesOut.from_domain(view.others_captures)
                if view.others_captures
                else None
            ),
            handled_captures=[
                HandledCaptureOut.from_domain(h) for h in view.handled_captures
            ],
        )


class WorkSummaryResponse(BaseModel):
    """What needs the reader on the Work page: how many lines its Needs you section
    holds, and the one that leads it."""

    needs_you: int
    lead: FirstViewLine | None

    @classmethod
    def from_domain(cls, view: FirstView) -> WorkSummaryResponse:
        lines = view.needs_you
        return cls(
            needs_you=len(lines),
            lead=FirstViewLine.from_domain(lines[0]) if lines else None,
        )


class UndoDoneResponse(BaseModel):
    """``applied``: the status came back. ``held``: the item changed since, so the undo
    waits for you on the review page with both values."""

    state: Literal["applied", "held"]


class ProjectPageResponse(BaseModel):
    """A project for its reader (``first_view.project_page``'s rule): its line, its
    owner and target, and its work as Next, Waiting, and settled."""

    project: FirstViewProject
    facts: str
    next: list[FirstViewLine]
    waiting: list[FirstViewLine]
    settled: list[FirstViewLine]
    settled_heading: str

    @classmethod
    def from_domain(cls, page: ProjectPage) -> ProjectPageResponse:
        return cls(
            project=FirstViewProject.from_domain(page.project),
            facts=page.facts,
            next=[FirstViewLine.from_domain(x) for x in page.next],
            waiting=[FirstViewLine.from_domain(x) for x in page.waiting],
            settled=[FirstViewLine.from_domain(x) for x in page.settled],
            settled_heading=page.settled_heading,
        )


class AgentWaitingResponse(BaseModel):
    """What one agent (its token's name) has waiting for the reader: ``count``, the
    Proposed items and held changes that Yes to all settles."""

    token_name: str
    proposals: int
    held: int
    count: int

    @classmethod
    def of(cls, waiting: AgentWaiting) -> AgentWaitingResponse:
        return cls(
            token_name=waiting.token_name,
            proposals=len(waiting.proposals),
            held=len(waiting.held),
            count=waiting.count,
        )


class YesToAllRequest(BaseModel):
    token_name: str = Field(min_length=1)


class YesToAllResponse(BaseModel):
    said_yes: int
