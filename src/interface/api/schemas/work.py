"""Schemas for ``/api/v1/work``: the Work pages. No ref appears in a response."""

from datetime import date, datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from src.application.use_cases.work.first_view import FirstView, Line, Section
from src.application.use_cases.work.notices import NewItem
from src.application.use_cases.work.reads import TrackerRead
from src.domain.entities.work import (
    DateKind,
    ItemStatus,
    ItemType,
    PartyKind,
    Pick,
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
    flags: list[str]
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
    created_at: datetime

    @classmethod
    def build(cls, read: TrackerRead, item: WorkItem) -> WorkItemResponse:
        view = read.views[item.id]
        return cls(
            id=item.id,
            type=item.type,
            title=item.title,
            parent_id=item.parent_id,
            status=item.status,
            state=view.state,
            flags=list(view.flags),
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
        return cls(
            as_of=read.now,
            items=[WorkItemResponse.build(read, i) for i in read.items.values()],
            links=[WorkLinkResponse.model_validate(x) for x in read.links],
            parties=[PartyResponse.model_validate(p) for p in read.parties.values()],
            places=[PlaceResponse.model_validate(p) for p in read.places.values()],
        )


class ChangeResponse(ChangeFields):
    settled_by_person_id: UUID | None
    settled_at: datetime | None
    settled_outcome: SettledOutcome | None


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


class UndoResponse(Response):
    """``undone`` False: someone changed the field since, so both values are shown."""

    undone: bool
    agent_value: str | None
    current_value: str | None
    restored_value: str | None


# --- The first view ------------------------------------------------------


class FirstViewLine(BaseModel):
    """One line. ``status_by``, ``status_source``, ``status_at``: who last set the status,
    from what, and when; ``stale`` says the status may be out of date."""

    id: UUID
    type: ItemType
    title: str
    state: str
    project_id: UUID | None
    project_title: str | None
    when: date | None
    detail: str | None
    status_by: str | None
    status_source: str | None
    status_at: datetime | None
    stale: bool
    flags: list[str]

    @classmethod
    def from_domain(cls, line: Line) -> FirstViewLine:
        project = (
            line.project if line.project and line.project.id != line.item.id else None
        )
        return cls(
            id=line.item.id,
            type=line.item.type,
            title=line.item.title,
            state=line.state,
            project_id=project.id if project else None,
            project_title=project.title if project else None,
            when=line.when,
            detail=line.detail,
            status_by=line.status_by,
            status_source=line.status_source,
            status_at=line.status_at,
            stale=line.stale,
            flags=list(line.flags),
        )


class FirstViewSection(BaseModel):
    lines: list[FirstViewLine]
    more: int

    @classmethod
    def from_domain(cls, section: Section) -> FirstViewSection:
        return cls(
            lines=[FirstViewLine.from_domain(x) for x in section.lines],
            more=section.more,
        )


class FirstViewStep(BaseModel):
    position: int
    text: str
    projects: list[FirstViewLine]


class CaptureOut(Response):
    id: UUID
    text: str
    captured_at: datetime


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
    as_of: datetime
    priority_list_writer_id: UUID | None
    priority_list_written_at: datetime | None
    steps: list[FirstViewStep]
    decisions_due: FirstViewSection
    mine: FirstViewSection
    waiting: FirstViewSection
    firm_dues: FirstViewSection
    held: int
    agent_changes: int
    captures: list[CaptureOut]

    @classmethod
    def from_domain(cls, view: FirstView) -> FirstViewResponse:
        lst = view.priority_list
        return cls(
            as_of=view.as_of,
            priority_list_writer_id=lst.writer_person_id if lst else None,
            priority_list_written_at=lst.written_at if lst else None,
            steps=[
                FirstViewStep(
                    position=s.position,
                    text=s.text,
                    projects=[FirstViewLine.from_domain(p) for p in s.projects],
                )
                for s in view.steps
            ],
            decisions_due=FirstViewSection.from_domain(view.decisions_due),
            mine=FirstViewSection.from_domain(view.mine),
            waiting=FirstViewSection.from_domain(view.waiting),
            firm_dues=FirstViewSection.from_domain(view.firm_dues),
            held=view.held,
            agent_changes=view.agent_changes,
            captures=[CaptureOut.model_validate(c) for c in view.captures],
        )


class UndoDoneResponse(BaseModel):
    """``applied``: the status came back. ``held``: the item changed since, so the undo
    waits for you on the review page with both values."""

    state: Literal["applied", "held"]
