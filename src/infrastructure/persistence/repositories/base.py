from abc import abstractmethod
from datetime import date, datetime
from uuid import UUID

from sqlalchemy import CursorResult, Select, delete as sa_delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.expression import Executable

from src.infrastructure.persistence.models.base import Base


def date_year_prefix(year: int) -> str:
    return f"{year:04d}-"


def date_month_prefix(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}-"


def optional_uuid(value: str | None) -> UUID | None:
    """A nullable id column as a UUID, or None."""
    return UUID(value) if value else None


def optional_str(value: UUID | None) -> str | None:
    """A nullable id as its column string, or None."""
    return str(value) if value else None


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

    async def get_by_id(self, id: UUID) -> TEntity | None:
        result = await self._session.get(self._model_class, str(id))
        return self._to_domain(result) if result else None

    async def get_by_ids(self, ids: list[UUID]) -> list[TEntity]:
        if not ids:
            return []
        stmt = select(self._model_class).where(
            self._model_class.id.in_([str(i) for i in ids])  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType, reportUnknownArgumentType]
        )
        return await self._many(stmt)

    async def get_all(self) -> list[TEntity]:
        return await self._many(select(self._model_class))

    async def _many(self, stmt: Select[TModel]) -> list[TEntity]:
        """Every row ``stmt`` selects, in its order."""
        return [
            self._to_domain(m) for m in (await self._session.execute(stmt)).scalars()
        ]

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
    async def delete(self, id: UUID) -> bool:
        stmt = sa_delete(self._model_class).where(self._model_class.id == str(id))  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType, reportUnknownArgumentType]
        result = await self._session.execute(stmt)
        await self._session.flush()
        return isinstance(result, CursorResult) and result.rowcount > 0
