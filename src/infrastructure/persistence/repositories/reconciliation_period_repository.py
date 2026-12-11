from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, or_

from src.domain.entities.reconciliation_period import ReconciliationPeriod
from src.infrastructure.persistence.models.reconciliation_period_model import (
    ReconciliationPeriodModel,
)
from src.infrastructure.persistence.repositories.base import (
    BaseRepository,
    optional_datetime,
    optional_iso,
)


class ReconciliationPeriodRepository(
    BaseRepository[ReconciliationPeriod, ReconciliationPeriodModel]
):
    _model_class = ReconciliationPeriodModel

    @staticmethod
    def _to_domain(model: ReconciliationPeriodModel) -> ReconciliationPeriod:
        return ReconciliationPeriod(
            id=UUID(model.id),
            year=model.year,
            month=model.month,
            is_finalized=model.is_finalized,
            finalized_at=optional_datetime(model.finalized_at),
            notes=model.notes,
            created_at=datetime.fromisoformat(model.created_at),
        )

    @staticmethod
    def _to_model(entity: ReconciliationPeriod) -> ReconciliationPeriodModel:
        return ReconciliationPeriodModel(
            id=str(entity.id),
            year=entity.year,
            month=entity.month,
            is_finalized=entity.is_finalized,
            finalized_at=optional_iso(entity.finalized_at),
            notes=entity.notes,
            created_at=entity.created_at.isoformat(),
        )

    async def get_by_period(self, year: int, month: int) -> ReconciliationPeriod | None:
        return await self._first(
            self._select(
                ReconciliationPeriodModel.year == year,
                ReconciliationPeriodModel.month == month,
            )
        )

    async def get_by_periods(
        self, periods: set[tuple[int, int]]
    ) -> list[ReconciliationPeriod]:
        if not periods:
            return []
        conditions = [
            and_(
                ReconciliationPeriodModel.year == year,
                ReconciliationPeriodModel.month == month,
            )
            for year, month in periods
        ]
        return await self._where(or_(*conditions))

    async def get_by_year(self, year: int) -> list[ReconciliationPeriod]:
        return await self._where(ReconciliationPeriodModel.year == year)
