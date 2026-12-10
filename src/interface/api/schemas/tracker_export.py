"""``/api/ext/v1/tracker/version`` and ``/export``: the read-only copy's contract.

Every record has fixed keys in a fixed order; a key is null when unset, never left out.
Records are sorted by ref (items) or by id (the rest), so a copy diffs cleanly. Linked
items are ref plus name, so one line of the copy answers a search. History is only in
``changes``; current records hold no old values. No money figure appears anywhere.
"""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel

from src.application.use_cases.work.export import TrackerExport
from src.application.use_cases.work.reads import TrackerRead
from src.domain.entities.person import Person
from src.domain.entities.work import (
    DateKind,
    Party,
    TrackerChange,
    WorkItem,
    format_ref,
)


class VersionResponse(BaseModel):
    """The newest change's id; null before the first change."""

    version: str | None


class ItemRef(BaseModel):
    ref: str
    name: str


class PartyRef(BaseModel):
    """A party, and the household people it stands for: one for a person, both for the
    two together, none for a firm."""

    id: UUID
    name: str
    person_ids: list[UUID]


class PersonRef(BaseModel):
    person_id: UUID
    name: str


class PlaceRef(BaseModel):
    id: UUID
    name: str


class ExportDate(BaseModel):
    value: date | None
    source: str
    confirmed_on: date | None


class ExportItem(BaseModel):
    ref: str
    former_ids: list[str]
    title: str
    type: str
    status: str
    state: str
    flags: list[str]
    owner: PersonRef | None
    parent: ItemRef | None
    blocked_by: list[ItemRef]
    places: list[PlaceRef]
    doer: PartyRef | None
    waiting_on: PartyRef | None
    asked_on: date | None
    expect_by: date | None
    target: date | None
    firm_due: date | None
    firm_due_set_by: PartyRef | None
    miss_cost: str | None
    lead_time_days: int | None
    start: ExportDate | None
    finish: ExportDate | None
    booked: ExportDate | None
    started: ExportDate | None
    starts_after: date | None
    forecast: date | None
    health: str | None
    undated: int
    decide_by: date | None
    area: str | None
    area_key: str | None
    shared_with: str | None
    pick: str | None
    decided_by: str | None
    outcome: str | None
    merged_into: ItemRef | None
    notes: str
    created_at: datetime


class ExportParty(BaseModel):
    id: UUID
    name: str
    kind: str
    other_names: list[str]
    member_of: PlaceRef | None
    reach_by: PlaceRef | None
    referred_by: PlaceRef | None
    trade: str | None
    license: str | None
    person_ids: list[UUID]


class ExportPlace(BaseModel):
    id: UUID
    name: str
    other_names: list[str]
    part_of: PlaceRef | None
    area_key: str | None


class ExportStep(BaseModel):
    position: int
    text: str
    items: list[ItemRef]


class ExportPriorityList(BaseModel):
    id: UUID
    writer: PersonRef | None
    written_at: datetime
    steps: list[ExportStep]


class ExportCapture(BaseModel):
    """Filled from v1.17.8: a thought captured on a notice, until filed or dismissed."""

    id: UUID
    person_id: UUID
    text: str
    captured_at: datetime
    filed_as: str | None
    dismissed_reason: str | None


class ExportChange(BaseModel):
    id: UUID
    at: datetime
    actor_kind: str
    person_id: UUID | None
    for_person_id: UUID | None
    token_name: str | None
    role: str | None
    channel: str
    record_table: str
    record_id: UUID
    ref: str | None
    field: str
    value_read: str | None
    old_value: str | None
    new_value: str | None
    why: str
    source: str | None
    state: str
    reverses_change_id: UUID | None


class ExportResponse(BaseModel):
    version: str | None
    exported_at: datetime
    items: list[ExportItem]
    parties: list[ExportParty]
    places: list[ExportPlace]
    priority_lists: list[ExportPriorityList]
    captures: list[ExportCapture]
    changes: list[ExportChange]

    @classmethod
    def build(cls, export: TrackerExport) -> ExportResponse:
        return _Builder(export).response()


class _Builder:
    def __init__(self, export: TrackerExport) -> None:
        self.export = export
        self.read: TrackerRead = export.read
        self.persons: dict[UUID, Person] = {p.id: p for p in export.persons}

    def item_ref(self, item_id: UUID | None) -> ItemRef | None:
        item = self.read.items.get(item_id) if item_id else None
        return ItemRef(ref=format_ref(item.ref), name=item.title) if item else None

    def ref_of(self, item_id: UUID | None) -> str | None:
        found = self.item_ref(item_id)
        return found.ref if found else None

    def person(self, person_id: UUID | None) -> PersonRef | None:
        p = self.persons.get(person_id) if person_id else None
        return PersonRef(person_id=p.id, name=p.name) if p else None

    def person_ids(self, party: Party) -> list[UUID]:
        if party.person_id is not None:
            return [party.person_id]
        members = [
            m.person_id
            for m in self.read.parties.values()
            if m.member_of_id == party.id and m.person_id is not None
        ]
        return sorted(members, key=str)

    def party(self, party_id: UUID | None) -> PartyRef | None:
        party = self.read.parties.get(party_id) if party_id else None
        if party is None:
            return None
        return PartyRef(id=party.id, name=party.name, person_ids=self.person_ids(party))

    def owner(self, item: WorkItem) -> PersonRef | None:
        node: WorkItem | None = item
        seen: set[UUID] = set()
        while node is not None and node.id not in seen:
            seen.add(node.id)
            if node.owner_person_id is not None:
                return self.person(node.owner_person_id)
            node = self.read.items.get(node.parent_id) if node.parent_id else None
        return None

    def date(self, item_id: UUID, kind: DateKind) -> ExportDate | None:
        found = next(
            (d for d in self.read.dates if d.item_id == item_id and d.kind == kind),
            None,
        )
        if found is None:
            return None
        return ExportDate(
            value=found.value, source=found.source, confirmed_on=found.confirmed_on
        )

    def item(self, item: WorkItem) -> ExportItem:
        view = self.read.views[item.id]
        place_names = {p.id: p.name for p in self.read.places.values()}
        return ExportItem(
            ref=format_ref(item.ref),
            former_ids=sorted(self.read.former_ids.get(item.id, [])),
            title=item.title,
            type=item.type,
            status=item.status,
            state=view.state,
            flags=list(view.flags),
            owner=self.owner(item),
            parent=self.item_ref(item.parent_id),
            blocked_by=[
                r
                for x in self.read.links
                if x.item_id == item.id
                and (r := self.item_ref(x.blocker_id)) is not None
            ],
            places=[
                PlaceRef(id=ip.place_id, name=place_names[ip.place_id])
                for ip in self.read.item_places
                if ip.item_id == item.id and ip.place_id in place_names
            ],
            doer=self.party(item.doer_party_id),
            waiting_on=self.party(item.waiting_on_party_id),
            asked_on=item.asked_on,
            expect_by=item.expect_by,
            target=item.target,
            firm_due=item.firm_due,
            firm_due_set_by=self.party(item.firm_due_set_by_party_id),
            miss_cost=item.miss_cost,
            lead_time_days=item.lead_time_days,
            start=self.date(item.id, "start"),
            finish=self.date(item.id, "finish"),
            booked=self.date(item.id, "booked"),
            started=self.date(item.id, "started"),
            starts_after=view.starts_after,
            forecast=view.forecast,
            health=view.health,
            undated=view.undated,
            decide_by=view.decide_by,
            area=self.read.areas.get(item.id),
            area_key=item.area_key,
            shared_with=item.shared_with,
            pick=item.pick,
            decided_by=item.decided_by,
            outcome=item.outcome,
            merged_into=self.item_ref(item.merged_into_id),
            notes=item.notes,
            created_at=item.created_at,
        )

    def response(self) -> ExportResponse:
        read = self.read
        party_names = {p.id: p.name for p in read.parties.values()}
        place_names = {p.id: p.name for p in read.places.values()}
        refs = {i.id: format_ref(i.ref) for i in read.items.values()}
        return ExportResponse(
            version=self.export.version,
            exported_at=read.now,
            items=[
                self.item(i) for i in sorted(read.items.values(), key=lambda i: i.ref)
            ],
            parties=[
                ExportParty(
                    id=p.id,
                    name=p.name,
                    kind=p.kind,
                    other_names=list(p.other_names),
                    member_of=_named(p.member_of_id, party_names),
                    reach_by=_named(p.reach_by_id, party_names),
                    referred_by=_named(p.referred_by_id, party_names),
                    trade=p.trade,
                    license=p.license,
                    person_ids=self.person_ids(p),
                )
                for p in sorted(read.parties.values(), key=lambda p: str(p.id))
            ],
            places=[
                ExportPlace(
                    id=p.id,
                    name=p.name,
                    other_names=list(p.other_names),
                    part_of=_named(p.part_of_id, place_names),
                    area_key=p.area_key,
                )
                for p in sorted(read.places.values(), key=lambda p: str(p.id))
            ],
            priority_lists=[
                ExportPriorityList(
                    id=lst.id,
                    writer=self.person(lst.writer_person_id),
                    written_at=lst.written_at,
                    steps=[
                        ExportStep(
                            position=s.position,
                            text=s.text,
                            items=[
                                r
                                for i in s.item_ids
                                if (r := self.item_ref(i)) is not None
                            ],
                        )
                        for s in lst.steps
                    ],
                )
                for lst in sorted(read.priority_lists, key=lambda lst: str(lst.id))
            ],
            captures=[
                ExportCapture(
                    id=c.id,
                    person_id=c.person_id,
                    text=c.text,
                    captured_at=c.captured_at,
                    filed_as=self.ref_of(c.filed_item_id),
                    dismissed_reason=c.dismissed_reason,
                )
                for c in sorted(self.export.captures, key=lambda c: str(c.id))
            ],
            changes=[
                _change(c, refs.get(c.record_id))
                for c in sorted(self.export.changes, key=lambda c: str(c.id))
            ],
        )


def _named(record_id: UUID | None, names: dict[UUID, str]) -> PlaceRef | None:
    if record_id is None or record_id not in names:
        return None
    return PlaceRef(id=record_id, name=names[record_id])


def _change(c: TrackerChange, ref: str | None) -> ExportChange:
    return ExportChange(
        id=c.id,
        at=c.at,
        actor_kind=c.actor_kind,
        person_id=c.person_id,
        for_person_id=c.for_person_id,
        token_name=c.token_name,
        role=c.role,
        channel=c.channel,
        record_table=c.record_table,
        record_id=c.record_id,
        ref=ref,
        field=c.field,
        value_read=c.value_read,
        old_value=c.old_value,
        new_value=c.new_value,
        why=c.why,
        source=c.source,
        state=c.state,
        reverses_change_id=c.reverses_change_id,
    )


class OpenItemsResponse(BaseModel):
    """Open items (open, on hold, or decided), each as the export records it, with what
    would show progress: doer, waiting on, asked on, the booked date, the firm due, and
    the ``no_news`` flag on underway work with no change for 14 days."""

    items: list[ExportItem]


class NoticeSectionOut(BaseModel):
    heading: str
    lines: list[str]


class NoticeOut(BaseModel):
    person_id: UUID
    name: str
    sections: list[NoticeSectionOut]


class NoticesResponse(BaseModel):
    date: date
    notices: list[NoticeOut]


class TickRequest(BaseModel):
    person_id: UUID
    event_id: str
    at: datetime


class TickResponse(BaseModel):
    ref: str
    status: str
    state: str


class CaptureRequest(BaseModel):
    person_id: UUID
    event_id: str
    text: str
    at: datetime


class CaptureResponse(BaseModel):
    id: UUID
