from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.entities.money_snapshot import AreaSnapshot, CostLineSnapshot
from src.infrastructure.persistence.models.money_snapshot_models import (
    AreaSnapshotModel,
    CostLineSnapshotModel,
)


def _dec(value: str | None) -> Decimal | None:
    return Decimal(value) if value is not None else None


def _str(value: Decimal | None) -> str | None:
    return str(value) if value is not None else None


def _area(m: AreaSnapshotModel) -> AreaSnapshot:
    return AreaSnapshot(
        id=UUID(m.id),
        push_id=UUID(m.push_id),
        as_of=date.fromisoformat(m.as_of),
        received_at=datetime.fromisoformat(m.received_at),
        area_key=m.area_key,
        name=m.name,
        budget=_dec(m.budget),
        committed=_dec(m.committed),
        forecast=_dec(m.forecast),
        spent=_dec(m.spent),
    )


def _line(m: CostLineSnapshotModel) -> CostLineSnapshot:
    return CostLineSnapshot(
        id=UUID(m.id),
        push_id=UUID(m.push_id),
        as_of=date.fromisoformat(m.as_of),
        received_at=datetime.fromisoformat(m.received_at),
        line_key=m.line_key,
        area_key=m.area_key,
        item_ref=m.item_ref,
        label=m.label,
        low=_dec(m.low),
        high=_dec(m.high),
        basis=m.basis,
        committed=_dec(m.committed),
        paid=_dec(m.paid),
        forecast=_dec(m.forecast),
        payee=m.payee,
    )


class MoneySnapshotRepository:
    """Snapshots are only ever added; a later push for a date wins on read."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(
        self, areas: list[AreaSnapshot], lines: list[CostLineSnapshot]
    ) -> None:
        self._session.add_all([
            AreaSnapshotModel(
                id=str(a.id),
                push_id=str(a.push_id),
                as_of=a.as_of.isoformat(),
                received_at=a.received_at.isoformat(),
                area_key=a.area_key,
                name=a.name,
                budget=_str(a.budget),
                committed=_str(a.committed),
                forecast=_str(a.forecast),
                spent=_str(a.spent),
            )
            for a in areas
        ])
        self._session.add_all([
            CostLineSnapshotModel(
                id=str(c.id),
                push_id=str(c.push_id),
                as_of=c.as_of.isoformat(),
                received_at=c.received_at.isoformat(),
                line_key=c.line_key,
                area_key=c.area_key,
                item_ref=c.item_ref,
                label=c.label,
                low=_str(c.low),
                high=_str(c.high),
                basis=c.basis,
                committed=_str(c.committed),
                paid=_str(c.paid),
                forecast=_str(c.forecast),
                payee=c.payee,
            )
            for c in lines
        ])
        await self._session.flush()

    async def _newest_push(self) -> str | None:
        stmt = (
            select(AreaSnapshotModel.push_id)
            .order_by(
                AreaSnapshotModel.as_of.desc(), AreaSnapshotModel.received_at.desc()
            )
            .limit(1)
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def newest(self) -> tuple[list[AreaSnapshot], list[CostLineSnapshot]]:
        push = await self._newest_push()
        if push is None:
            return [], []
        areas = await self._session.execute(
            select(AreaSnapshotModel)
            .where(AreaSnapshotModel.push_id == push)
            .order_by(AreaSnapshotModel.area_key)
        )
        lines = await self._session.execute(
            select(CostLineSnapshotModel)
            .where(CostLineSnapshotModel.push_id == push)
            .order_by(CostLineSnapshotModel.line_key)
        )
        return [_area(m) for m in areas.scalars()], [_line(m) for m in lines.scalars()]

    async def area_history(self) -> list[AreaSnapshot]:
        rows = [
            _area(m)
            for m in (
                await self._session.execute(
                    select(AreaSnapshotModel).order_by(
                        AreaSnapshotModel.as_of, AreaSnapshotModel.received_at
                    )
                )
            ).scalars()
        ]
        newest_push: dict[date, UUID] = {}
        for a in rows:
            newest_push[a.as_of] = a.push_id
        return [a for a in rows if newest_push[a.as_of] == a.push_id]
