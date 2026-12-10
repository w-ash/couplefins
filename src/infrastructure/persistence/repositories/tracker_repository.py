"""SQLAlchemy repositories of the work tracker. None has a delete (rule 7)."""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.entities.work import (
    ACTOR_KINDS,
    CHANGE_STATES,
    CHANNELS,
    DATE_KINDS,
    ITEM_STATUSES,
    ITEM_TYPES,
    PARTY_KINDS,
    PICKS,
    SETTLED_OUTCOMES,
    SHARED_WITH,
    ItemDate,
    ItemPlace,
    Party,
    Place,
    PriorityList,
    PriorityStep,
    TrackerChange,
    WorkCapture,
    WorkItem,
    WorkLink,
)
from src.domain.exceptions import NotFoundError
from src.domain.literals import parse_literal
from src.infrastructure.persistence.models.work_models import (
    WORK_ITEM_REF_SEQ,
    NoticeEventModel,
    PartyModel,
    PlaceModel,
    PriorityListModel,
    PriorityListStepItemModel,
    PriorityListStepModel,
    TrackerChangeModel,
    TrackerImportKeyModel,
    WorkCaptureModel,
    WorkItemDateModel,
    WorkItemFormerIdModel,
    WorkItemModel,
    WorkItemPlaceModel,
    WorkLinkModel,
)
from src.infrastructure.persistence.repositories.base import (
    NoDeleteRepository,
    optional_str,
    optional_uuid,
)

# The one advisory lock key for tracker graph writes ("cfwg" in ASCII).
GRAPH_LOCK_KEY = 0x63667767


def _d(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def _ds(value: date | None) -> str | None:
    return value.isoformat() if value else None


def _maybe[S: str](raw: str | None, allowed: tuple[S, ...], what: str) -> S | None:
    return parse_literal(raw, allowed, what) if raw else None


def _names(value: str) -> tuple[str, ...]:
    return tuple(n for n in value.split("\n") if n)


class WorkItemRepository(NoDeleteRepository[WorkItem, WorkItemModel]):
    _model_class = WorkItemModel

    @staticmethod
    def _to_domain(model: WorkItemModel) -> WorkItem:
        return WorkItem(
            id=UUID(model.id),
            ref=model.ref,
            type=parse_literal(model.type, ITEM_TYPES, "item type"),
            title=model.title,
            parent_id=optional_uuid(model.parent_id),
            status=parse_literal(model.status, ITEM_STATUSES, "item status"),
            owner_person_id=optional_uuid(model.owner_person_id),
            doer_party_id=optional_uuid(model.doer_party_id),
            waiting_on_party_id=optional_uuid(model.waiting_on_party_id),
            asked_on=_d(model.asked_on),
            expect_by=_d(model.expect_by),
            target=_d(model.target),
            firm_due=_d(model.firm_due),
            firm_due_set_by_party_id=optional_uuid(model.firm_due_set_by_party_id),
            miss_cost=model.miss_cost,
            lead_time_days=model.lead_time_days,
            area_key=model.area_key,
            shared_with=_maybe(model.shared_with, SHARED_WITH, "sharing"),
            notes=model.notes,
            pick=_maybe(model.pick, PICKS, "pick"),
            decided_by=model.decided_by,
            outcome=model.outcome,
            fallback_option_id=optional_uuid(model.fallback_option_id),
            replaces_id=optional_uuid(model.replaces_id),
            merged_into_id=optional_uuid(model.merged_into_id),
            created_at=datetime.fromisoformat(model.created_at),
        )

    @staticmethod
    def _to_model(entity: WorkItem) -> WorkItemModel:
        return WorkItemModel(
            id=str(entity.id),
            ref=entity.ref,
            type=entity.type,
            title=entity.title,
            parent_id=optional_str(entity.parent_id),
            status=entity.status,
            owner_person_id=optional_str(entity.owner_person_id),
            doer_party_id=optional_str(entity.doer_party_id),
            waiting_on_party_id=optional_str(entity.waiting_on_party_id),
            asked_on=_ds(entity.asked_on),
            expect_by=_ds(entity.expect_by),
            target=_ds(entity.target),
            firm_due=_ds(entity.firm_due),
            firm_due_set_by_party_id=optional_str(entity.firm_due_set_by_party_id),
            miss_cost=entity.miss_cost,
            lead_time_days=entity.lead_time_days,
            area_key=entity.area_key,
            shared_with=entity.shared_with,
            notes=entity.notes,
            pick=entity.pick,
            decided_by=entity.decided_by,
            outcome=entity.outcome,
            fallback_option_id=optional_str(entity.fallback_option_id),
            replaces_id=optional_str(entity.replaces_id),
            merged_into_id=optional_str(entity.merged_into_id),
            created_at=entity.created_at.isoformat(),
        )

    async def get_by_ref(self, ref: int) -> WorkItem | None:
        stmt = select(WorkItemModel).where(WorkItemModel.ref == ref)
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return self._to_domain(model) if model else None

    async def list_all(self) -> list[WorkItem]:
        stmt = select(WorkItemModel).order_by(WorkItemModel.ref)
        return [
            self._to_domain(m) for m in (await self._session.execute(stmt)).scalars()
        ]

    async def next_ref(self) -> int:
        return int(
            (
                await self._session.execute(select(WORK_ITEM_REF_SEQ.next_value()))
            ).scalar_one()
        )

    async def get_for_update(self, id: UUID) -> WorkItem | None:
        stmt = (
            select(WorkItemModel)
            .where(WorkItemModel.id == str(id))
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return self._to_domain(model) if model else None

    async def lock_graph(self) -> None:
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(:key)"), {"key": GRAPH_LOCK_KEY}
        )


class ItemDateRepository(NoDeleteRepository[ItemDate, WorkItemDateModel]):
    _model_class = WorkItemDateModel

    @staticmethod
    def _to_domain(model: WorkItemDateModel) -> ItemDate:
        return ItemDate(
            id=UUID(model.id),
            item_id=UUID(model.item_id),
            kind=parse_literal(model.kind, DATE_KINDS, "date kind"),
            value=_d(model.value),
            source=model.source,
            confirmed_on=_d(model.confirmed_on),
        )

    @staticmethod
    def _to_model(entity: ItemDate) -> WorkItemDateModel:
        return WorkItemDateModel(
            id=str(entity.id),
            item_id=str(entity.item_id),
            kind=entity.kind,
            value=_ds(entity.value),
            source=entity.source,
            confirmed_on=_ds(entity.confirmed_on),
        )

    async def list_all(self) -> list[ItemDate]:
        return await self.get_all()

    async def list_for(self, item_id: UUID) -> list[ItemDate]:
        stmt = select(WorkItemDateModel).where(
            WorkItemDateModel.item_id == str(item_id)
        )
        return [
            self._to_domain(m) for m in (await self._session.execute(stmt)).scalars()
        ]


class WorkLinkRepository(NoDeleteRepository[WorkLink, WorkLinkModel]):
    _model_class = WorkLinkModel

    @staticmethod
    def _to_domain(model: WorkLinkModel) -> WorkLink:
        return WorkLink(
            id=UUID(model.id),
            item_id=UUID(model.item_id),
            blocker_id=UUID(model.blocker_id),
            added_change_id=optional_uuid(model.added_change_id),
            ended_change_id=optional_uuid(model.ended_change_id),
        )

    @staticmethod
    def _to_model(entity: WorkLink) -> WorkLinkModel:
        return WorkLinkModel(
            id=str(entity.id),
            item_id=str(entity.item_id),
            blocker_id=str(entity.blocker_id),
            added_change_id=optional_str(entity.added_change_id),
            ended_change_id=optional_str(entity.ended_change_id),
        )

    async def list_all(self) -> list[WorkLink]:
        return await self.get_all()

    async def list_active(self) -> list[WorkLink]:
        stmt = select(WorkLinkModel).where(WorkLinkModel.ended_change_id.is_(None))
        return [
            self._to_domain(m) for m in (await self._session.execute(stmt)).scalars()
        ]


class ItemPlaceRepository(NoDeleteRepository[ItemPlace, WorkItemPlaceModel]):
    _model_class = WorkItemPlaceModel

    @staticmethod
    def _to_domain(model: WorkItemPlaceModel) -> ItemPlace:
        return ItemPlace(
            id=UUID(model.id),
            item_id=UUID(model.item_id),
            place_id=UUID(model.place_id),
            ended_change_id=optional_uuid(model.ended_change_id),
        )

    @staticmethod
    def _to_model(entity: ItemPlace) -> WorkItemPlaceModel:
        return WorkItemPlaceModel(
            id=str(entity.id),
            item_id=str(entity.item_id),
            place_id=str(entity.place_id),
            ended_change_id=optional_str(entity.ended_change_id),
        )

    async def list_active(self) -> list[ItemPlace]:
        stmt = select(WorkItemPlaceModel).where(
            WorkItemPlaceModel.ended_change_id.is_(None)
        )
        return [
            self._to_domain(m) for m in (await self._session.execute(stmt)).scalars()
        ]


class FormerIdRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_all(self) -> dict[UUID, list[str]]:
        stmt = select(WorkItemFormerIdModel).order_by(WorkItemFormerIdModel.former_id)
        found: dict[UUID, list[str]] = {}
        for m in (await self._session.execute(stmt)).scalars():
            found.setdefault(UUID(m.item_id), []).append(m.former_id)
        return found

    async def item_for(self, former_id: str) -> UUID | None:
        model = await self._session.get(WorkItemFormerIdModel, former_id)
        return UUID(model.item_id) if model else None

    async def add(self, former_id: str, item_id: UUID) -> None:
        self._session.add(
            WorkItemFormerIdModel(former_id=former_id, item_id=str(item_id))
        )
        await self._session.flush()

    async def move(self, former_id: str, item_id: UUID) -> None:
        model = await self._session.get(WorkItemFormerIdModel, former_id)
        if model is None:
            raise NotFoundError(f"Former ID {former_id} not found")
        model.item_id = str(item_id)
        await self._session.flush()


class PartyRepository(NoDeleteRepository[Party, PartyModel]):
    _model_class = PartyModel

    @staticmethod
    def _to_domain(model: PartyModel) -> Party:
        return Party(
            id=UUID(model.id),
            name=model.name,
            kind=parse_literal(model.kind, PARTY_KINDS, "party kind"),
            other_names=_names(model.other_names),
            member_of_id=optional_uuid(model.member_of_id),
            reach_by_id=optional_uuid(model.reach_by_id),
            trade=model.trade,
            license=model.license,
            referred_by_id=optional_uuid(model.referred_by_id),
            acts_for_person_id=optional_uuid(model.acts_for_person_id),
            person_id=optional_uuid(model.person_id),
        )

    @staticmethod
    def _to_model(entity: Party) -> PartyModel:
        return PartyModel(
            id=str(entity.id),
            name=entity.name,
            kind=entity.kind,
            other_names="\n".join(entity.other_names),
            member_of_id=optional_str(entity.member_of_id),
            reach_by_id=optional_str(entity.reach_by_id),
            trade=entity.trade,
            license=entity.license,
            referred_by_id=optional_str(entity.referred_by_id),
            acts_for_person_id=optional_str(entity.acts_for_person_id),
            person_id=optional_str(entity.person_id),
        )

    async def list_all(self) -> list[Party]:
        stmt = select(PartyModel).order_by(func.lower(PartyModel.name), PartyModel.id)
        return [
            self._to_domain(m) for m in (await self._session.execute(stmt)).scalars()
        ]


class PlaceRepository(NoDeleteRepository[Place, PlaceModel]):
    _model_class = PlaceModel

    @staticmethod
    def _to_domain(model: PlaceModel) -> Place:
        return Place(
            id=UUID(model.id),
            name=model.name,
            other_names=_names(model.other_names),
            part_of_id=optional_uuid(model.part_of_id),
            area_key=model.area_key,
        )

    @staticmethod
    def _to_model(entity: Place) -> PlaceModel:
        return PlaceModel(
            id=str(entity.id),
            name=entity.name,
            other_names="\n".join(entity.other_names),
            part_of_id=optional_str(entity.part_of_id),
            area_key=entity.area_key,
        )

    async def list_all(self) -> list[Place]:
        stmt = select(PlaceModel).order_by(func.lower(PlaceModel.name), PlaceModel.id)
        return [
            self._to_domain(m) for m in (await self._session.execute(stmt)).scalars()
        ]


class PriorityListRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_all(self) -> list[PriorityList]:
        lists = (
            (
                await self._session.execute(
                    select(PriorityListModel).order_by(
                        PriorityListModel.written_at.desc(), PriorityListModel.id
                    )
                )
            )
            .scalars()
            .all()
        )
        steps = (
            (
                await self._session.execute(
                    select(PriorityListStepModel).order_by(
                        PriorityListStepModel.position
                    )
                )
            )
            .scalars()
            .all()
        )
        links = (
            (await self._session.execute(select(PriorityListStepItemModel)))
            .scalars()
            .all()
        )
        items_by_step: dict[str, list[UUID]] = {}
        for link in links:
            items_by_step.setdefault(link.step_id, []).append(UUID(link.item_id))
        steps_by_list: dict[str, list[PriorityStep]] = {}
        for s in steps:
            steps_by_list.setdefault(s.list_id, []).append(
                PriorityStep(
                    id=UUID(s.id),
                    position=s.position,
                    text=s.text,
                    item_ids=tuple(sorted(items_by_step.get(s.id, []), key=str)),
                )
            )
        return [
            PriorityList(
                id=UUID(m.id),
                writer_person_id=UUID(m.writer_person_id),
                written_at=datetime.fromisoformat(m.written_at),
                steps=tuple(steps_by_list.get(m.id, [])),
            )
            for m in lists
        ]

    async def add(self, entity: PriorityList) -> PriorityList:
        self._session.add(
            PriorityListModel(
                id=str(entity.id),
                writer_person_id=str(entity.writer_person_id),
                written_at=entity.written_at.isoformat(),
            )
        )
        await self._session.flush()
        for step in entity.steps:
            self._session.add(
                PriorityListStepModel(
                    id=str(step.id),
                    list_id=str(entity.id),
                    position=step.position,
                    text=step.text,
                )
            )
        await self._session.flush()
        for step in entity.steps:
            for item_id in step.item_ids:
                self._session.add(
                    PriorityListStepItemModel(
                        step_id=str(step.id), item_id=str(item_id)
                    )
                )
        await self._session.flush()
        return entity


class TrackerChangeRepository(NoDeleteRepository[TrackerChange, TrackerChangeModel]):
    _model_class = TrackerChangeModel

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)
        # The newest change this unit of work wrote, so its commit can move the version.
        self.last_written: str | None = None

    @staticmethod
    def _to_domain(model: TrackerChangeModel) -> TrackerChange:
        return TrackerChange(
            id=UUID(model.id),
            at=datetime.fromisoformat(model.at),
            actor_kind=parse_literal(model.actor_kind, ACTOR_KINDS, "actor kind"),
            person_id=optional_uuid(model.person_id),
            for_person_id=optional_uuid(model.for_person_id),
            token_name=model.token_name,
            role=model.role,
            channel=parse_literal(model.channel, CHANNELS, "channel"),
            record_table=model.record_table,
            record_id=UUID(model.record_id),
            field=model.field,
            value_read=model.value_read,
            old_value=model.old_value,
            new_value=model.new_value,
            why=model.why,
            source=model.source,
            state=parse_literal(model.state, CHANGE_STATES, "change state"),
            reverses_change_id=optional_uuid(model.reverses_change_id),
            settled_by_person_id=optional_uuid(model.settled_by_person_id),
            settled_at=datetime.fromisoformat(model.settled_at)
            if model.settled_at
            else None,
            settled_outcome=_maybe(model.settled_outcome, SETTLED_OUTCOMES, "outcome"),
        )

    @staticmethod
    def _to_model(entity: TrackerChange) -> TrackerChangeModel:
        return TrackerChangeModel(
            id=str(entity.id),
            at=entity.at.isoformat(),
            actor_kind=entity.actor_kind,
            person_id=optional_str(entity.person_id),
            for_person_id=optional_str(entity.for_person_id),
            token_name=entity.token_name,
            role=entity.role,
            channel=entity.channel,
            record_table=entity.record_table,
            record_id=str(entity.record_id),
            field=entity.field,
            value_read=entity.value_read,
            old_value=entity.old_value,
            new_value=entity.new_value,
            why=entity.why,
            source=entity.source,
            state=entity.state,
            reverses_change_id=optional_str(entity.reverses_change_id),
            settled_by_person_id=optional_str(entity.settled_by_person_id),
            settled_at=entity.settled_at.isoformat() if entity.settled_at else None,
            settled_outcome=entity.settled_outcome,
        )

    async def add_batch(self, changes: list[TrackerChange]) -> None:
        self._session.add_all([self._to_model(c) for c in changes])
        await self._session.flush()
        if changes:
            self.last_written = str(changes[-1].id)

    async def save(self, entity: TrackerChange) -> TrackerChange:
        saved = await super().save(entity)
        self.last_written = str(entity.id)
        return saved

    async def newest_id(self) -> str | None:
        stmt = (
            select(TrackerChangeModel.id)
            .order_by(TrackerChangeModel.seq.desc())
            .limit(1)
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def list_for_records(self, record_ids: list[UUID]) -> list[TrackerChange]:
        if not record_ids:
            return []
        stmt = (
            select(TrackerChangeModel)
            .where(TrackerChangeModel.record_id.in_([str(r) for r in record_ids]))
            .order_by(TrackerChangeModel.at.desc(), TrackerChangeModel.seq.desc())
        )
        return [
            self._to_domain(m) for m in (await self._session.execute(stmt)).scalars()
        ]

    async def list_all(self) -> list[TrackerChange]:
        stmt = select(TrackerChangeModel).order_by(
            TrackerChangeModel.at, TrackerChangeModel.seq
        )
        return [
            self._to_domain(m) for m in (await self._session.execute(stmt)).scalars()
        ]

    async def list_by_state(self, state: str) -> list[TrackerChange]:
        stmt = (
            select(TrackerChangeModel)
            .where(TrackerChangeModel.state == state)
            .order_by(TrackerChangeModel.at.desc(), TrackerChangeModel.seq.desc())
        )
        return [
            self._to_domain(m) for m in (await self._session.execute(stmt)).scalars()
        ]

    async def list_by_actor(self, actor_kind: str) -> list[TrackerChange]:
        stmt = (
            select(TrackerChangeModel)
            .where(TrackerChangeModel.actor_kind == actor_kind)
            .order_by(TrackerChangeModel.at.desc(), TrackerChangeModel.seq.desc())
        )
        return [
            self._to_domain(m) for m in (await self._session.execute(stmt)).scalars()
        ]

    async def last_change_times(self) -> dict[UUID, datetime]:
        stmt = select(
            TrackerChangeModel.record_id, func.max(TrackerChangeModel.at)
        ).group_by(TrackerChangeModel.record_id)
        rows = (await self._session.execute(stmt)).all()
        return {UUID(r[0]): datetime.fromisoformat(r[1]) for r in rows}


class TrackerImportRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def find(self, kind: str, keys: list[str]) -> dict[str, UUID]:
        if not keys:
            return {}
        stmt = select(TrackerImportKeyModel).where(
            TrackerImportKeyModel.kind == kind, TrackerImportKeyModel.key.in_(keys)
        )
        return {
            m.key: UUID(m.record_id)
            for m in (await self._session.execute(stmt)).scalars()
        }

    async def add(self, kind: str, key: str, record_id: UUID, at: datetime) -> None:
        self._session.add(
            TrackerImportKeyModel(
                kind=kind, key=key, record_id=str(record_id), imported_at=at.isoformat()
            )
        )
        await self._session.flush()


class CaptureRepository(NoDeleteRepository[WorkCapture, WorkCaptureModel]):
    _model_class = WorkCaptureModel

    @staticmethod
    def _to_domain(model: WorkCaptureModel) -> WorkCapture:
        return WorkCapture(
            id=UUID(model.id),
            person_id=UUID(model.person_id),
            text=model.text,
            captured_at=datetime.fromisoformat(model.captured_at),
            event_id=model.event_id,
            filed_item_id=optional_uuid(model.filed_item_id),
            dismissed_reason=model.dismissed_reason,
        )

    @staticmethod
    def _to_model(entity: WorkCapture) -> WorkCaptureModel:
        return WorkCaptureModel(
            id=str(entity.id),
            person_id=str(entity.person_id),
            text=entity.text,
            captured_at=entity.captured_at.isoformat(),
            event_id=entity.event_id,
            filed_item_id=optional_str(entity.filed_item_id),
            dismissed_reason=entity.dismissed_reason,
        )

    async def list_all(self) -> list[WorkCapture]:
        stmt = select(WorkCaptureModel).order_by(
            WorkCaptureModel.captured_at, WorkCaptureModel.id
        )
        return [
            self._to_domain(m) for m in (await self._session.execute(stmt)).scalars()
        ]


class NoticeEventRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def reply_for(self, event_id: str) -> str | None:
        model = await self._session.get(NoticeEventModel, event_id)
        return model.reply if model else None

    async def add(
        self,
        event_id: str,
        kind: str,
        person_id: UUID,
        ref: str | None,
        at: datetime,
        reply: str,
    ) -> None:
        self._session.add(
            NoticeEventModel(
                event_id=event_id,
                kind=kind,
                person_id=str(person_id),
                ref=ref,
                received_at=at.isoformat(),
                reply=reply,
            )
        )
        await self._session.flush()
