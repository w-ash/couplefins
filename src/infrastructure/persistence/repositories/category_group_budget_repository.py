from decimal import Decimal
from uuid import UUID

from sqlalchemy import ColumnElement

from src.domain.entities.category_group_budget import CategoryGroupBudget
from src.infrastructure.persistence.models.category_group_budget_model import (
    CategoryGroupBudgetModel,
)
from src.infrastructure.persistence.repositories.base import (
    BaseRepository,
    optional_str,
    optional_uuid,
)


class CategoryGroupBudgetRepository(
    BaseRepository[CategoryGroupBudget, CategoryGroupBudgetModel]
):
    _model_class = CategoryGroupBudgetModel

    @staticmethod
    def _to_domain(model: CategoryGroupBudgetModel) -> CategoryGroupBudget:
        return CategoryGroupBudget(
            id=UUID(model.id),
            group_id=UUID(model.group_id),
            monthly_amount=Decimal(model.monthly_amount),
            year=model.year,
            month=model.month,
            person_id=optional_uuid(model.person_id),
        )

    @staticmethod
    def _to_model(entity: CategoryGroupBudget) -> CategoryGroupBudgetModel:
        return CategoryGroupBudgetModel(
            id=str(entity.id),
            group_id=str(entity.group_id),
            monthly_amount=str(entity.monthly_amount),
            year=entity.year,
            month=entity.month,
            person_id=optional_str(entity.person_id),
        )

    @staticmethod
    def _person_filter(person_id: UUID | None) -> ColumnElement[bool]:
        if person_id is None:
            return CategoryGroupBudgetModel.person_id.is_(None)
        return CategoryGroupBudgetModel.person_id == str(person_id)

    async def get_by_month(
        self, year: int, month: int, person_id: UUID | None
    ) -> list[CategoryGroupBudget]:
        return await self._where(
            CategoryGroupBudgetModel.year == year,
            CategoryGroupBudgetModel.month == month,
            self._person_filter(person_id),
        )

    async def get_by_year(
        self, year: int, person_id: UUID | None
    ) -> list[CategoryGroupBudget]:
        return await self._where(
            CategoryGroupBudgetModel.year == year, self._person_filter(person_id)
        )

    async def get_by_group_id(self, group_id: UUID) -> list[CategoryGroupBudget]:
        return await self._where(CategoryGroupBudgetModel.group_id == str(group_id))

    async def delete_by_group_id(self, group_id: UUID) -> int:
        return await self._delete_where(
            CategoryGroupBudgetModel.group_id == str(group_id)
        )
