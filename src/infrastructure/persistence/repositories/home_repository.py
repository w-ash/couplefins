"""SQLAlchemy repositories of the home records. None has a delete (rule 7)."""

from collections.abc import Collection, Mapping, Sequence
from datetime import UTC, datetime
from typing import Final, cast
from uuid import UUID

from sqlalchemy import (
    ColumnElement,
    and_,
    bindparam,
    func,
    insert,
    inspect,
    literal_column,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, distinct_on
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from src.domain.entities.home import (
    ACTOR_KINDS,
    CHANGE_STATES,
    CHANNELS,
    DATE_KINDS,
    ITEM_STATUSES,
    ITEM_TYPES,
    PARTY_KINDS,
    PICKS,
    PRIORITIES,
    SETTLED_OUTCOMES,
    SHARED_WITH,
    Blocker,
    Capture,
    Change,
    DateKind,
    Item,
    ItemDate,
    ItemPlace,
    Party,
    Phase,
    Place,
)
from src.domain.exceptions import NotFoundError
from src.domain.literals import parse_literal
from src.infrastructure.persistence.models.base import Base
from src.infrastructure.persistence.models.home_models import (
    ITEM_REF_SEQ,
    CaptureModel,
    ChangeModel,
    ItemBlockerModel,
    ItemDateModel,
    ItemFormerIdModel,
    ItemModel,
    ItemPlaceModel,
    NoticeEventModel,
    PartyModel,
    PhaseModel,
    PlaceModel,
)
from src.infrastructure.persistence.repositories.base import (
    NoDeleteRepository,
    id_strs,
    optional_date,
    optional_datetime,
    optional_iso,
    optional_str,
    optional_uuid,
)
from src.infrastructure.persistence.repositories.home_erase import erase_items

# Advisory lock keys, in ASCII: home graph writes ("cfwg"), and an agent's party
# ("cfnp") and place ("cfnl") writes, which check a name is free before saving it.
GRAPH_LOCK_KEY = 0x63667767
PARTY_NAMES_LOCK_KEY = 0x63666E70
PLACE_NAMES_LOCK_KEY = 0x63666E6C
# An agent's phase writes ("cfnh"), as for parties and places.
PHASE_NAMES_LOCK_KEY = 0x63666E68


def _maybe[S: str](raw: str | None, allowed: tuple[S, ...], what: str) -> S | None:
    return parse_literal(raw, allowed, what) if raw else None


def _names(value: str) -> tuple[str, ...]:
    return tuple(n for n in value.split("\n") if n)


async def _insert_all(
    session: AsyncSession, model_class: type[Base], models: Sequence[Base]
) -> None:
    """Insert new rows of one table in one statement, whatever their number.

    Each column goes as one array, and ``unnest ... WITH ORDINALITY`` turns the arrays
    back into rows in the list's order, so an identity column numbers them in that
    order. A column the database fills (an identity) is left out. Pending ORM rows are
    flushed first, so rows this insert names exist.
    """
    if not models:
        return
    await session.flush()
    columns = [c for c in inspect(model_class).columns if c.identity is None]
    names = [c.name for c in columns]
    arrays = [
        bindparam(
            f"col_{i}",
            [cast(object, getattr(m, c.key)) for m in models],
            type_=ARRAY(c.type),
        )
        for i, c in enumerate(columns)
    ]
    rows = (
        func
        .unnest(*arrays)
        .table_valued(*names, with_ordinality="row_order")
        .render_derived(name="new_rows")
    )
    picked: list[ColumnElement[object]] = [rows.c[n] for n in names]
    await session.execute(
        insert(model_class).from_select(
            names, select(*picked).order_by(rows.c["row_order"])
        )
    )


class _HomeRepository[TEntity, TModel: Base](NoDeleteRepository[TEntity, TModel]):
    async def add_batch(self, entities: Sequence[TEntity]) -> None:
        """Insert new records in one statement."""
        await _insert_all(
            self._session, self._model_class, [self._to_model(e) for e in entities]
        )

    async def _lock(self, key: int) -> None:
        """Take an advisory lock until the transaction ends."""
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(:key)"), {"key": key}
        )


class ItemRepository(_HomeRepository[Item, ItemModel]):
    _model_class = ItemModel

    @staticmethod
    def _to_domain(model: ItemModel) -> Item:
        return Item(
            id=UUID(model.id),
            ref=model.ref,
            type=parse_literal(model.type, ITEM_TYPES, "item type"),
            title=model.title,
            parent_id=optional_uuid(model.parent_id),
            status=parse_literal(model.status, ITEM_STATUSES, "item status"),
            owner_person_id=optional_uuid(model.owner_person_id),
            doer_party_id=optional_uuid(model.doer_party_id),
            waiting_on_party_id=optional_uuid(model.waiting_on_party_id),
            asked_on=optional_date(model.asked_on),
            expect_by=optional_date(model.expect_by),
            target=optional_date(model.target),
            firm_due=optional_date(model.firm_due),
            firm_due_set_by_party_id=optional_uuid(model.firm_due_set_by_party_id),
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
            phase_id=optional_uuid(model.phase_id),
            priority=_maybe(model.priority, PRIORITIES, "priority"),
            position=model.position,
            created_at=datetime.fromisoformat(model.created_at),
        )

    @staticmethod
    def _to_model(entity: Item) -> ItemModel:
        return ItemModel(
            id=str(entity.id),
            ref=entity.ref,
            type=entity.type,
            title=entity.title,
            parent_id=optional_str(entity.parent_id),
            status=entity.status,
            owner_person_id=optional_str(entity.owner_person_id),
            doer_party_id=optional_str(entity.doer_party_id),
            waiting_on_party_id=optional_str(entity.waiting_on_party_id),
            asked_on=optional_iso(entity.asked_on),
            expect_by=optional_iso(entity.expect_by),
            target=optional_iso(entity.target),
            firm_due=optional_iso(entity.firm_due),
            firm_due_set_by_party_id=optional_str(entity.firm_due_set_by_party_id),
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
            phase_id=optional_str(entity.phase_id),
            priority=entity.priority,
            position=entity.position,
            created_at=entity.created_at.isoformat(),
        )

    async def get_by_ref(self, ref: int) -> Item | None:
        stmt = select(ItemModel).where(ItemModel.ref == ref)
        return await self._one(stmt)

    async def list_all(self) -> list[Item]:
        stmt = select(ItemModel).order_by(ItemModel.ref)
        return await self._many(stmt)

    async def next_refs(self, count: int) -> list[int]:
        if not count:
            return []
        stmt = select(ITEM_REF_SEQ.next_value()).select_from(
            func.generate_series(1, count)
        )
        return sorted(int(r) for r in (await self._session.execute(stmt)).scalars())

    async def get_for_update(self, id: UUID) -> Item | None:
        stmt = (
            select(ItemModel)
            .where(ItemModel.id == str(id))
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return await self._one(stmt)

    async def set_positions(self, positions: Mapping[UUID, int]) -> None:
        # Through the session's rows, so a later read sees the positions; only the
        # column that changed is written.
        stmt = select(ItemModel).where(ItemModel.id.in_(id_strs(positions)))
        for model in (await self._session.execute(stmt)).scalars():
            model.position = positions[UUID(model.id)]
        await self._session.flush()

    async def lock_graph(self) -> None:
        await self._lock(GRAPH_LOCK_KEY)

    async def erase(self, ids: Collection[UUID]) -> None:
        await erase_items(self._session, ids)


class ItemDateRepository(_HomeRepository[ItemDate, ItemDateModel]):
    _model_class = ItemDateModel

    @staticmethod
    def _to_domain(model: ItemDateModel) -> ItemDate:
        return ItemDate(
            id=UUID(model.id),
            item_id=UUID(model.item_id),
            kind=parse_literal(model.kind, DATE_KINDS, "date kind"),
            value=optional_date(model.value),
            source=model.source,
            confirmed_on=optional_date(model.confirmed_on),
        )

    @staticmethod
    def _to_model(entity: ItemDate) -> ItemDateModel:
        return ItemDateModel(
            id=str(entity.id),
            item_id=str(entity.item_id),
            kind=entity.kind,
            value=optional_iso(entity.value),
            source=entity.source,
            confirmed_on=optional_iso(entity.confirmed_on),
        )

    async def list_all(self) -> list[ItemDate]:
        return await self.get_all()

    async def get_for(self, item_id: UUID, kind: DateKind) -> ItemDate | None:
        stmt = select(ItemDateModel).where(
            ItemDateModel.item_id == str(item_id), ItemDateModel.kind == kind
        )
        return await self._one(stmt)


class BlockerRepository(_HomeRepository[Blocker, ItemBlockerModel]):
    _model_class = ItemBlockerModel

    @staticmethod
    def _to_domain(model: ItemBlockerModel) -> Blocker:
        return Blocker(
            id=UUID(model.id),
            item_id=UUID(model.item_id),
            blocker_id=UUID(model.blocker_id),
            added_change_id=optional_uuid(model.added_change_id),
            ended_change_id=optional_uuid(model.ended_change_id),
        )

    @staticmethod
    def _to_model(entity: Blocker) -> ItemBlockerModel:
        return ItemBlockerModel(
            id=str(entity.id),
            item_id=str(entity.item_id),
            blocker_id=str(entity.blocker_id),
            added_change_id=optional_str(entity.added_change_id),
            ended_change_id=optional_str(entity.ended_change_id),
        )

    async def list_active(self) -> list[Blocker]:
        stmt = select(ItemBlockerModel).where(
            ItemBlockerModel.ended_change_id.is_(None)
        )
        return await self._many(stmt)


class ItemPlaceRepository(_HomeRepository[ItemPlace, ItemPlaceModel]):
    _model_class = ItemPlaceModel

    @staticmethod
    def _to_domain(model: ItemPlaceModel) -> ItemPlace:
        return ItemPlace(
            id=UUID(model.id),
            item_id=UUID(model.item_id),
            place_id=UUID(model.place_id),
            ended_change_id=optional_uuid(model.ended_change_id),
        )

    @staticmethod
    def _to_model(entity: ItemPlace) -> ItemPlaceModel:
        return ItemPlaceModel(
            id=str(entity.id),
            item_id=str(entity.item_id),
            place_id=str(entity.place_id),
            ended_change_id=optional_str(entity.ended_change_id),
        )

    async def ended_by(self, change_id: UUID) -> ItemPlace | None:
        stmt = select(ItemPlaceModel).where(
            ItemPlaceModel.ended_change_id == str(change_id)
        )
        found = await self._many(stmt)
        return found[0] if found else None

    async def list_active(self) -> list[ItemPlace]:
        stmt = select(ItemPlaceModel).where(ItemPlaceModel.ended_change_id.is_(None))
        return await self._many(stmt)


class ItemFormerIdRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_all(self) -> dict[UUID, list[str]]:
        stmt = select(ItemFormerIdModel).order_by(ItemFormerIdModel.former_id)
        found: dict[UUID, list[str]] = {}
        for m in (await self._session.execute(stmt)).scalars():
            found.setdefault(UUID(m.item_id), []).append(m.former_id)
        return found

    async def item_for(self, former_id: str) -> UUID | None:
        model = await self._session.get(ItemFormerIdModel, former_id)
        return UUID(model.item_id) if model else None

    async def items_for(self, former_ids: Sequence[str]) -> dict[str, UUID]:
        if not former_ids:
            return {}
        stmt = select(ItemFormerIdModel).where(
            ItemFormerIdModel.former_id.in_(former_ids)
        )
        return {
            m.former_id: UUID(m.item_id)
            for m in (await self._session.execute(stmt)).scalars()
        }

    async def add_batch(self, pairs: Sequence[tuple[str, UUID]]) -> None:
        await _insert_all(
            self._session,
            ItemFormerIdModel,
            [ItemFormerIdModel(former_id=f, item_id=str(i)) for f, i in pairs],
        )

    async def move(self, former_id: str, item_id: UUID) -> None:
        model = await self._session.get(ItemFormerIdModel, former_id)
        if model is None:
            raise NotFoundError(f"Former ID {former_id} not found")
        model.item_id = str(item_id)
        await self._session.flush()


class PartyRepository(_HomeRepository[Party, PartyModel]):
    _model_class = PartyModel

    async def lock_names(self) -> None:
        await self._lock(PARTY_NAMES_LOCK_KEY)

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
            person_id=optional_uuid(model.person_id),
            merged_into_id=optional_uuid(model.merged_into_id),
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
            person_id=optional_str(entity.person_id),
            merged_into_id=optional_str(entity.merged_into_id),
        )

    async def list_all(self) -> list[Party]:
        stmt = select(PartyModel).order_by(func.lower(PartyModel.name), PartyModel.id)
        return await self._many(stmt)


class PlaceRepository(_HomeRepository[Place, PlaceModel]):
    _model_class = PlaceModel

    async def lock_names(self) -> None:
        await self._lock(PLACE_NAMES_LOCK_KEY)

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
        return await self._many(stmt)


class PhaseRepository(_HomeRepository[Phase, PhaseModel]):
    _model_class = PhaseModel

    async def lock_names(self) -> None:
        await self._lock(PHASE_NAMES_LOCK_KEY)

    @staticmethod
    def _to_domain(model: PhaseModel) -> Phase:
        return Phase(
            id=UUID(model.id),
            name=model.name,
            position=model.position,
            starts_on=optional_date(model.starts_on),
            ends_on=optional_date(model.ends_on),
        )

    @staticmethod
    def _to_model(entity: Phase) -> PhaseModel:
        return PhaseModel(
            id=str(entity.id),
            name=entity.name,
            position=entity.position,
            starts_on=optional_iso(entity.starts_on),
            ends_on=optional_iso(entity.ends_on),
        )

    async def list_all(self) -> list[Phase]:
        """Every phase in order: by position, then name."""
        stmt = select(PhaseModel).order_by(
            PhaseModel.position, func.lower(PhaseModel.name), PhaseModel.id
        )
        return await self._many(stmt)


# A literal, not a bind parameter, so a cached generic plan still matches the partial
# index ``ix_changes_newest``.
_APPLIED: Final = ChangeModel.state == literal_column("'applied'")

# Not a change of a party merge or of its undo. Each makes its changes at one time,
# one of them to the merged party's ``merged_into_id``.
_merge = aliased(ChangeModel)
_NOT_A_PARTY_MERGE: Final = ChangeModel.at.not_in(
    select(_merge.at).where(
        _merge.record_kind == "party", _merge.field == "merged_into_id"
    )
)


class ChangeRepository(_HomeRepository[Change, ChangeModel]):
    _model_class = ChangeModel

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)
        # Whether this unit of work wrote a change, so its commit moves the version.
        self.wrote = False
        # The (record kind, record id) pairs of the changes this unit of work wrote,
        # first written first.
        self.touched: dict[tuple[str, UUID], None] = {}

    @staticmethod
    def _to_domain(model: ChangeModel) -> Change:
        return Change(
            id=UUID(model.id),
            at=datetime.fromisoformat(model.at),
            actor_kind=parse_literal(model.actor_kind, ACTOR_KINDS, "actor kind"),
            person_id=optional_uuid(model.person_id),
            for_person_id=optional_uuid(model.for_person_id),
            token_name=model.token_name,
            role=model.role,
            channel=parse_literal(model.channel, CHANNELS, "channel"),
            record_kind=model.record_kind,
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
            settled_at=optional_datetime(model.settled_at),
            settled_outcome=_maybe(model.settled_outcome, SETTLED_OUTCOMES, "outcome"),
            agent_label=model.agent_label,
        )

    @staticmethod
    def _to_model(entity: Change) -> ChangeModel:
        return ChangeModel(
            id=str(entity.id),
            # In UTC, so the stored text sorts in time order.
            at=entity.at.astimezone(UTC).isoformat(),
            actor_kind=entity.actor_kind,
            person_id=optional_str(entity.person_id),
            for_person_id=optional_str(entity.for_person_id),
            token_name=entity.token_name,
            role=entity.role,
            channel=entity.channel,
            record_kind=entity.record_kind,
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
            settled_at=optional_iso(entity.settled_at),
            settled_outcome=entity.settled_outcome,
            agent_label=entity.agent_label,
        )

    async def add_batch(self, entities: Sequence[Change]) -> None:
        await super().add_batch(entities)
        self.wrote = self.wrote or bool(entities)
        self.touched.update(
            dict.fromkeys((c.record_kind, c.record_id) for c in entities)
        )

    async def save(self, entity: Change) -> Change:
        saved = await super().save(entity)
        self.wrote = True
        self.touched[saved.record_kind, saved.record_id] = None
        return saved

    async def newest_id(self) -> str | None:
        stmt = select(ChangeModel.id).order_by(ChangeModel.seq.desc()).limit(1)
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def _newest_first(self, condition: ColumnElement[bool]) -> list[Change]:
        return await self._many(
            select(ChangeModel)
            .where(condition)
            .order_by(ChangeModel.at.desc(), ChangeModel.seq.desc())
        )

    async def _oldest_first(self, *conditions: ColumnElement[bool]) -> list[Change]:
        return await self._many(
            select(ChangeModel)
            .where(*conditions)
            .order_by(ChangeModel.at, ChangeModel.seq)
        )

    async def list_for_records(self, record_ids: list[UUID]) -> list[Change]:
        if not record_ids:
            return []
        return await self._newest_first(ChangeModel.record_id.in_(id_strs(record_ids)))

    async def list_all(self) -> list[Change]:
        return await self._oldest_first()

    async def newest_applied(self, fields: Collection[str]) -> list[Change]:
        if not fields:
            return []
        # The newest per field and record from the index alone (``ix_changes_newest``),
        # then those rows.
        newest = (
            select(ChangeModel.seq)
            .where(ChangeModel.field.in_(fields), _APPLIED, _NOT_A_PARTY_MERGE)
            .ext(distinct_on(ChangeModel.field, ChangeModel.record_id))
            .order_by(
                ChangeModel.field,
                ChangeModel.record_id,
                ChangeModel.at.desc(),
                ChangeModel.seq.desc(),
            )
        )
        return await self._oldest_first(ChangeModel.seq.in_(newest))

    async def list_applied(self, record_ids: list[UUID], field: str) -> list[Change]:
        if not record_ids:
            return []
        return await self._oldest_first(
            ChangeModel.record_id.in_(id_strs(record_ids)),
            ChangeModel.field == field,
            _APPLIED,
        )

    async def list_since(
        self, at: datetime, actor_kind: str | None = None
    ) -> list[Change]:
        conditions = [ChangeModel.at >= at.astimezone(UTC).isoformat()]
        if actor_kind is not None:
            conditions.append(ChangeModel.actor_kind == actor_kind)
        return await self._oldest_first(*conditions)

    async def list_by_state(self, state: str) -> list[Change]:
        return await self._newest_first(ChangeModel.state == state)

    async def list_by_actor(self, actor_kind: str) -> list[Change]:
        return await self._newest_first(ChangeModel.actor_kind == actor_kind)

    async def change_times(
        self,
        actor_kind: str,
        bound: datetime | None,
        limit: int,
        *,
        newest_first: bool = True,
    ) -> list[datetime]:
        at = ChangeModel.at
        stmt = (
            select(at)
            .where(ChangeModel.actor_kind == actor_kind)
            .distinct()
            .order_by(at.desc() if newest_first else at)
            .limit(limit)
        )
        if bound is not None:
            text_bound = bound.astimezone(UTC).isoformat()
            stmt = stmt.where(at <= text_bound if newest_first else at >= text_bound)
        rows = (await self._session.execute(stmt)).scalars()
        return [datetime.fromisoformat(r) for r in rows]

    async def list_by_actor_between(
        self, actor_kind: str, start: datetime, end: datetime
    ) -> list[Change]:
        return await self._newest_first(
            and_(
                ChangeModel.actor_kind == actor_kind,
                ChangeModel.at >= start.astimezone(UTC).isoformat(),
                ChangeModel.at <= end.astimezone(UTC).isoformat(),
            )
        )

    async def last_change_times(self) -> dict[UUID, datetime]:
        stmt = (
            select(ChangeModel.record_id, func.max(ChangeModel.at))
            .where(ChangeModel.channel != "migration", _NOT_A_PARTY_MERGE)
            .group_by(ChangeModel.record_id)
        )
        rows = (await self._session.execute(stmt)).all()
        return {UUID(r[0]): datetime.fromisoformat(r[1]) for r in rows}


class CaptureRepository(NoDeleteRepository[Capture, CaptureModel]):
    _model_class = CaptureModel

    @staticmethod
    def _to_domain(model: CaptureModel) -> Capture:
        return Capture(
            id=UUID(model.id),
            person_id=UUID(model.person_id),
            text=model.text,
            captured_at=datetime.fromisoformat(model.captured_at),
            event_id=model.event_id,
            filed_item_id=optional_uuid(model.filed_item_id),
            dismissed_reason=model.dismissed_reason,
        )

    @staticmethod
    def _to_model(entity: Capture) -> CaptureModel:
        return CaptureModel(
            id=str(entity.id),
            person_id=str(entity.person_id),
            text=entity.text,
            captured_at=entity.captured_at.isoformat(),
            event_id=entity.event_id,
            filed_item_id=optional_str(entity.filed_item_id),
            dismissed_reason=entity.dismissed_reason,
        )

    async def list_all(self) -> list[Capture]:
        stmt = select(CaptureModel).order_by(CaptureModel.captured_at, CaptureModel.id)
        return await self._many(stmt)


class NoticeEventRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def reply_for(self, event_id: str) -> tuple[str, str] | None:
        model = await self._session.get(NoticeEventModel, event_id)
        return (model.kind, model.reply) if model else None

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
