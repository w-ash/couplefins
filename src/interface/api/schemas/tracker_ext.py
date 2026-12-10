"""``/api/ext/v1/tracker``: the import batch and the cutover checks."""

from datetime import UTC, date, datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, Field

from src.application.use_cases.work.checks import TrackerChecks
from src.application.use_cases.work.import_batch import (
    ImportBatch,
    ImportChange,
    ImportDate,
    ImportItem,
    ImportLink,
    ImportParty,
    ImportPlace,
    ImportResult,
    at_start_of,
)
from src.domain.entities.work import (
    DateKind,
    ItemStatus,
    ItemType,
    PartyKind,
    Pick,
    SharedWith,
)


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
    why: str = Field(min_length=1)
    source: str | None = None
    # Optional; the app keys a change by its content when none is sent.
    key: str | None = None
    # Accepted for the record's sake; every imported change is the import's.
    actor_kind: str | None = None
    channel: str | None = None


class ImportBatchRequest(BaseModel):
    parties: list[ImportPartyIn] = []
    places: list[ImportPlaceIn] = []
    items: list[ImportItemIn] = []
    links: list[ImportLinkIn] = []
    changes: list[ImportChangeIn] = []

    def to_domain(self) -> ImportBatch:
        return ImportBatch(
            parties=tuple(
                ImportParty(
                    key=p.key,
                    name=p.name,
                    kind=p.kind,
                    other_names=tuple(p.other_names),
                    member_of=p.member_of,
                    reach_by=p.reach_by,
                    referred_by=p.referred_by,
                    trade=p.trade,
                    license=p.license,
                    person_id=p.person_id,
                )
                for p in self.parties
            ),
            places=tuple(
                ImportPlace(
                    key=p.key,
                    name=p.name,
                    other_names=tuple(p.other_names),
                    part_of=p.part_of,
                    area_key=p.area_key,
                )
                for p in self.places
            ),
            items=tuple(_item(i) for i in self.items),
            links=tuple(
                ImportLink(item=x.item, blocker=x.blocker, key=x.key)
                for x in self.links
            ),
            changes=tuple(
                ImportChange(
                    item=c.item,
                    at=_aware(c.at),
                    field=c.field,
                    old_value=c.old_value,
                    new_value=c.new_value,
                    why=c.why,
                    source=c.source,
                    key=c.key,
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


def _item(i: ImportItemIn) -> ImportItem:
    return ImportItem(
        key=i.key,
        type=i.type,
        title=i.title,
        status=i.status,
        parent=i.parent,
        former_ids=tuple(i.former_ids),
        owner_person_id=i.owner_person_id,
        doer=i.doer,
        waiting_on=i.waiting_on,
        asked_on=i.asked_on,
        expect_by=i.expect_by,
        target=i.target,
        firm_due=i.firm_due,
        firm_due_set_by=i.firm_due_set_by,
        miss_cost=i.miss_cost,
        lead_time_days=i.lead_time_days,
        area_key=i.area_key,
        shared_with=i.shared_with,
        notes=i.notes,
        pick=i.pick,
        decided_by=i.decided_by,
        outcome=i.outcome,
        fallback=i.fallback,
        replaces=i.replaces,
        merged_into=i.merged_into,
        places=tuple(i.places),
        dates=tuple(
            ImportDate(
                kind=d.kind, value=d.value, source=d.source, confirmed_on=d.confirmed_on
            )
            for d in i.dates
        ),
    )


class ImportResponse(BaseModel):
    """Per kind (items, links, parties, places, changes): what was added and what the
    app already held; and the ref of every item in the batch, new or not."""

    added: dict[str, int]
    unchanged: dict[str, int]
    refs: dict[str, str]

    @classmethod
    def from_domain(cls, result: ImportResult) -> ImportResponse:
        return cls(
            added=dict(result.added),
            unchanged=dict(result.unchanged),
            refs=dict(result.refs),
        )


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
