"""``/api/ext/v1/tracker``: the import batch and the cutover checks."""

from datetime import UTC, date, datetime
from typing import Annotated
from uuid import UUID

from pydantic import (
    BaseModel,
    BeforeValidator,
    Field,
    StringConstraints,
    field_validator,
)

from src.application.use_cases._shared.command_validators import build_validated
from src.application.use_cases.work.checks import TrackerChecks
from src.application.use_cases.work.import_batch import (
    ImportBatch,
    ImportChange,
    ImportDate,
    ImportItem,
    ImportLink,
    ImportParty,
    ImportPlace,
)
from src.domain.entities.work import (
    DateKind,
    ItemStatus,
    ItemType,
    PartyKind,
    Pick,
    SharedWith,
    at_start_of,
    parse_ref,
)
from src.interface.api.schemas.types import Response


def _status_word(value: object) -> object:
    """Accept a status as written ("On hold") or as stored ("on_hold")."""
    return value.strip().lower().replace(" ", "_") if isinstance(value, str) else value


type StatusIn = Annotated[ItemStatus, BeforeValidator(_status_word)]


class ImportPartyIn(BaseModel):
    key: str = Field(min_length=1)
    name: str = Field(min_length=1)
    kind: PartyKind
    other_names: list[str] = []
    member_of: str | None = None
    reach_by: str | None = None
    referred_by: str | None = None
    trade: str | None = None
    license: str | None = None
    person_id: UUID | None = None


class ImportPlaceIn(BaseModel):
    key: str = Field(min_length=1)
    name: str = Field(min_length=1)
    other_names: list[str] = []
    part_of: str | None = None
    area_key: str | None = None


class ImportDateIn(BaseModel):
    kind: DateKind
    value: date | None
    source: str = ""
    confirmed_on: date | None = None


class ImportItemIn(BaseModel):
    key: str = Field(min_length=1)
    type: ItemType
    title: str = Field(min_length=1)
    status: StatusIn
    parent: str | None = None
    former_ids: list[str] = []
    owner_person_id: UUID | None = None
    doer: str | None = None
    waiting_on: str | None = None
    asked_on: date | None = None
    expect_by: date | None = None
    target: date | None = None
    firm_due: date | None = None
    firm_due_set_by: str | None = None
    miss_cost: str | None = None
    lead_time_days: int | None = None
    area_key: str | None = None
    shared_with: SharedWith | None = None
    notes: str = ""
    pick: Pick | None = None
    decided_by: str | None = None
    outcome: str | None = None
    fallback: str | None = None
    replaces: str | None = None
    merged_into: str | None = None
    places: list[str] = []
    dates: list[ImportDateIn] = []

    @field_validator("former_ids")
    @classmethod
    def _not_refs(cls, former_ids: list[str]) -> list[str]:
        """A former ID that reads as a ref (``W-1``, ``12``) could never be found."""
        refs = [f for f in former_ids if parse_ref(f) is not None]
        if refs:
            raise ValueError(f"{', '.join(refs)} reads as a ref, not a former ID")
        return former_ids

    @field_validator("dates")
    @classmethod
    def _one_of_each_kind(cls, dates: list[ImportDateIn]) -> list[ImportDateIn]:
        kinds = [d.kind for d in dates]
        twice = sorted({k for k in kinds if kinds.count(k) > 1})
        if twice:
            raise ValueError(
                f"one date of each kind; {', '.join(twice)} is given twice"
            )
        return dates


class ImportLinkIn(BaseModel):
    item: str
    blocker: str
    # Optional; the app keys a link by its item and blocker when none is sent.
    key: str | None = None


class ImportChangeIn(BaseModel):
    """A dated change from the old tracker. ``at`` is a date or a time."""

    item: str
    at: datetime | date
    field: str = Field(min_length=1)
    old_value: str | None = None
    new_value: str | None = None
    why: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    source: str | None = None
    # Optional; the app keys a change by its content when none is sent.
    key: str | None = None


class ImportBatchRequest(BaseModel):
    parties: list[ImportPartyIn] = []
    places: list[ImportPlaceIn] = []
    items: list[ImportItemIn] = []
    links: list[ImportLinkIn] = []
    changes: list[ImportChangeIn] = []

    def to_domain(self) -> ImportBatch:
        return ImportBatch(
            parties=tuple(
                build_validated(ImportParty, p.model_dump()) for p in self.parties
            ),
            places=tuple(
                build_validated(ImportPlace, p.model_dump()) for p in self.places
            ),
            items=tuple(
                build_validated(
                    ImportItem,
                    i.model_dump(exclude={"dates"}),
                    dates=tuple(
                        build_validated(ImportDate, d.model_dump()) for d in i.dates
                    ),
                )
                for i in self.items
            ),
            links=tuple(
                build_validated(ImportLink, x.model_dump()) for x in self.links
            ),
            changes=tuple(
                build_validated(
                    ImportChange,
                    c.model_dump(exclude={"at"}),
                    at=_aware(c.at),
                )
                for c in self.changes
            ),
        )


def _aware(at: datetime | date) -> datetime:
    """A change's time with its offset: a bare date (which parses as a naive midnight)
    or a time without an offset is taken as UTC, so every stored time compares."""
    if not isinstance(at, datetime):
        return at_start_of(at)
    return at if at.tzinfo is not None else at.replace(tzinfo=UTC)


class ImportResponse(Response):
    """Per kind (items, links, parties, places, changes): what was added and what the
    app already held; and the ref of every item in the batch, new or not."""

    added: dict[str, int]
    unchanged: dict[str, int]
    refs: dict[str, str]


class LinkRefs(BaseModel):
    item: str
    blocker: str


class ChecksResponse(BaseModel):
    """``counts`` by type, then status. ``unplaced``: open tasks and decisions not under
    a project; ``unowned``: those with no owner (Proposed aside). ``former_ids`` maps every
    former ID to its item's ref."""

    passed: bool
    counts: dict[str, dict[str, int]]
    links: list[LinkRefs]
    loops: list[list[str]]
    unplaced: list[str]
    unowned: list[str]
    former_ids: dict[str, str]

    @classmethod
    def from_domain(cls, checks: TrackerChecks) -> ChecksResponse:
        return cls(
            passed=checks.passed,
            counts={t: dict(by) for t, by in checks.counts.items()},
            links=[LinkRefs(item=i, blocker=b) for i, b in checks.links],
            loops=[list(loop) for loop in checks.loops],
            unplaced=list(checks.unplaced),
            unowned=list(checks.unowned),
            former_ids=dict(checks.former_ids),
        )
