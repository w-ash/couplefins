from abc import abstractmethod
from collections.abc import Iterable
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import CursorResult, Select, delete as sa_delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.expression import ColumnElement, Executable

from src.infrastructure.persistence.models.base import Base


def date_year_prefix(year: int) -> str:
    return f"{year:04d}-"


def date_month_prefix(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}-"


def optional_uuid(value: str | None) -> UUID | None:
    """A nullable id column as a UUID, or None."""
    return UUID(value) if value else None


def optional_str(value: UUID | Decimal | None) -> str | None:
    """A nullable id or amount as its column string, or None."""
    return str(value) if value is not None else None


def optional_decimal(value: str | None) -> Decimal | None:
    """A nullable amount column as a Decimal, or None."""
    return Decimal(value) if value is not None else None


def id_strs(ids: Iterable[UUID]) -> list[str]:
    """Ids as their column strings."""
    return [str(i) for i in ids]


def optional_date(value: str | None) -> date | None:
    """A nullable ISO date column as a date, or None."""
    return date.fromisoformat(value) if value else None


def optional_datetime(value: str | None) -> datetime | None:
    """A nullable ISO time column as a datetime, or None."""
    return datetime.fromisoformat(value) if value else None


def optional_iso(value: date | None) -> str | None:
    """A nullable date or datetime as its ISO column string, or None."""
    return value.isoformat() if value else None


class NoDeleteRepository[TEntity, TModel: Base]:
    """Reads and saves. Records whose history is permanent (service tokens, the
    tracker) use this base, which has no delete."""

    _model_class: type[TModel]

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    @abstractmethod
    def _to_domain(model: TModel) -> TEntity: ...

    @staticmethod
    @abstractmethod
    def _to_model(entity: TEntity) -> TModel: ...

    @property
    def _id(self) -> ColumnElement[str]:
        """The model's id column."""
        return self._model_class.id  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType, reportUnknownVariableType]

    async def get_by_id(self, id: UUID) -> TEntity | None:
        result = await self._session.get(self._model_class, str(id))
        return self._to_domain(result) if result else None

    async def get_by_ids(self, ids: list[UUID]) -> list[TEntity]:
        if not ids:
            return []
        return await self._where(self._id.in_(id_strs(ids)))

    async def get_all(self) -> list[TEntity]:
        return await self._many(select(self._model_class))

    async def _many(self, stmt: Select[TModel]) -> list[TEntity]:
        """Every row ``stmt`` selects, in its order."""
        return [
            self._to_domain(m) for m in (await self._session.execute(stmt)).scalars()
        ]

    def _select(self, *conditions: ColumnElement[bool]) -> Select[TModel]:
        """A select of the rows that meet all the conditions."""
        return select(self._model_class).where(*conditions)

    async def _where(self, *conditions: ColumnElement[bool]) -> list[TEntity]:
        """Every row that meets all the conditions."""
        return await self._many(self._select(*conditions))

    async def _first(self, stmt: Select[TModel]) -> TEntity | None:
        """The first row `stmt` selects, or None."""
        return await self._one(stmt.limit(1))

    async def _one(self, stmt: Select[TModel]) -> TEntity | None:
        """The one row ``stmt`` selects, or None."""
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return self._to_domain(model) if model else None

    async def save(self, entity: TEntity) -> TEntity:
        model = self._to_model(entity)
        merged = await self._session.merge(model)
        await self._session.flush()
        return self._to_domain(merged)

    async def save_batch(self, entities: list[TEntity]) -> list[TEntity]:
        models = [self._to_model(e) for e in entities]
        merged = [await self._session.merge(m) for m in models]
        await self._session.flush()
        return [self._to_domain(m) for m in merged]

    async def _execute_rowcount(self, stmt: Executable) -> int:
        result = await self._session.execute(stmt)
        await self._session.flush()
        if isinstance(result, CursorResult):
            return result.rowcount
        return 0

    async def count(self) -> int:
        result = await self._session.execute(
            select(func.count()).select_from(self._model_class)
        )
        return result.scalar_one()


class BaseRepository[TEntity, TModel: Base](NoDeleteRepository[TEntity, TModel]):
    async def _delete_where(self, *conditions: ColumnElement[bool]) -> int:
        """Delete every row that meets all the conditions; return how many."""
        return await self._execute_rowcount(
            sa_delete(self._model_class).where(*conditions)
        )

    async def delete(self, id: UUID) -> bool:
        return await self._delete_where(self._id == str(id)) > 0

    async def delete_by_ids(self, ids: list[UUID]) -> int:
        if not ids:
            return 0
        return await self._delete_where(self._id.in_(id_strs(ids)))
