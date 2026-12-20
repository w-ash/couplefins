"""Schemas for ``/api/v1/home``: the Home pages. No ref appears in a response."""

from collections.abc import Sequence
from datetime import date, datetime
from typing import Annotated, Final, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.application.use_cases.home.first_view import Line
from src.application.use_cases.home.history import History
from src.application.use_cases.home.notices import NewItem
from src.domain.entities.home import (
    POSITION_MAX,
    Change,
    ItemStatus,
    ItemType,
    PartyKind,
    Pick,
    Priority,
    SettledOutcome,
    SharedWith,
)
from src.domain.home_order import OrderGroup, ProjectGroup, StepGroup
from src.interface.api.schemas.home_export import ChangeFields
from src.interface.api.schemas.types import Response

# --- Reads ---------------------------------------------------------------


class ChangeResponse(ChangeFields):
    settled_by_person_id: UUID | None
    settled_at: datetime | None
    settled_outcome: SettledOutcome | None


class HistoryEntryResponse(Response):
    """One write in words (``history.HistoryEntry``), with the field changes behind
    them."""

    at: datetime
    day: str
    headline: str
    details: list[str]
    why: str | None
    by: str
    state: str | None
    changes: list[ChangeResponse]


class HistoryResponse(Response):
    """A record's history, newest first."""

    entries: list[HistoryEntryResponse]
    agents_note: str | None

    @classmethod
    def from_domain(cls, history: History) -> HistoryResponse:
        return cls.model_validate(history)


# Ten years. A stored lead time has no limit, so every row loads.
LEAD_TIME_MAX: Final = 3650


# --- Writes: every one says why ------------------------------------------


class _Why(BaseModel):
    why: str = Field(min_length=1, max_length=1000)


class ItemFields(BaseModel):
    """An item's fields a person may set, within their limits; only those sent change.
    Any other field is refused."""

    model_config = ConfigDict(extra="forbid")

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
    lead_time_days: int | None = Field(default=None, ge=0, le=LEAD_TIME_MAX)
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

    @field_validator("notes")
    @classmethod
    def _no_notes(cls, notes: str | None) -> str:
        """Null notes are none, which an item stores as an empty text."""
        return notes or ""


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


class ProjectGroupBody(Response):
    """The projects of one phase and priority; null is no phase, or no priority."""

    kind: Literal["project"]
    phase_id: UUID | None
    priority: Priority | None


class StepGroupBody(Response):
    """The items directly under one item."""

    kind: Literal["step"]
    parent_id: UUID


# A group items are ordered in (``home_order``), as the reads send it and a reorder
# takes it back.
type OrderGroupBody = Annotated[
    ProjectGroupBody | StepGroupBody, Field(discriminator="kind")
]


class ReorderRequest(BaseModel):
    """The group an item goes to, and the item there it goes before or after; with
    neither, it goes last."""

    group: OrderGroupBody
    before_id: UUID | None = None
    after_id: UUID | None = None

    @model_validator(mode="after")
    def _one_neighbor(self) -> Self:
        if self.before_id is not None and self.after_id is not None:
            raise ValueError("Give before_id or after_id, not both")
        return self

    def order_group(self) -> OrderGroup:
        if isinstance(self.group, StepGroupBody):
            return StepGroup(self.group.parent_id)
        return ProjectGroup(self.group.phase_id, self.group.priority)


class MoveItemRequest(_Why):
    type: ItemType
    parent_id: UUID | None = None
    pick: Pick | None = None


class MergeItemRequest(_Why):
    into_id: UUID


class AddBlockerRequest(_Why):
    blocker_id: UUID


class SetDateRequest(_Why):
    value: date | None
    source: str = Field(min_length=1, max_length=500)
    confirmed_on: date | None = None
    # The value the person read, kept beside the change.
    expect: str | None = None


class ItemPlaceRequest(_Why):
    place_id: UUID


class ChooseRequest(_Why):
    option_ids: list[UUID] = []
    outcome: str | None = None


class _OtherNames(BaseModel):
    other_names: list[str] | None = None

    @field_validator("other_names")
    @classmethod
    def _no_names(cls, names: list[str] | None) -> list[str]:
        """Null other names are none, which a record stores as an empty list."""
        return names or []


class PartyFields(_OtherNames):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    kind: PartyKind | None = None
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


class PlaceFields(_OtherNames):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    part_of_id: UUID | None = None
    area_key: str | None = None


class CreatePlaceRequest(_Why):
    name: str = Field(min_length=1, max_length=200)
    fields: PlaceFields = PlaceFields()


class UpdatePlaceRequest(_Why):
    changes: PlaceFields


class WriteResponse(BaseModel):
    """``id``: the record written. ``change_id``: the change the undo route takes to
    undo the write; null when the write changed nothing, or is one no undo takes back: a
    party or a place added, since nothing is deleted."""

    id: UUID
    change_id: UUID | None

    @classmethod
    def of(cls, record_id: UUID, change: Change | None) -> Self:
        return cls(id=record_id, change_id=change.id if change else None)


class UndoResponse(BaseModel):
    """``undone`` False: something the write set changed since, so nothing was written."""

    undone: bool


# --- The first view ------------------------------------------------------


class FirstViewLine(BaseModel):
    """The line that leads Needs you, as the Dashboard's Home card shows it: see
    ``first_view.Line``."""

    title: str
    meta: str
    late: bool

    @classmethod
    def from_domain(cls, line: Line) -> FirstViewLine:
        return cls(title=line.item.title, meta=line.meta, late=line.late)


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


class HomeSummaryResponse(BaseModel):
    """What needs the reader on the Home page: how many lines its Needs you section
    holds, and the one that leads it."""

    needs_you: int
    lead: FirstViewLine | None

    @classmethod
    def from_domain(cls, lines: Sequence[Line]) -> HomeSummaryResponse:
        return cls(
            needs_you=len(lines),
            lead=FirstViewLine.from_domain(lines[0]) if lines else None,
        )
