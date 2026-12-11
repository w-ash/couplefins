from collections.abc import Awaitable, Callable, Iterable
from typing import Protocol
from uuid import UUID

from src.domain.exceptions import NotFoundError


class HasId(Protocol):
    @property
    def id(self) -> UUID: ...


async def require_by_id[T](
    fetch: Callable[[UUID], Awaitable[T | None]],
    id: UUID,
    label: str,
) -> T:
    """Fetch an entity by ID or raise NotFoundError."""
    entity = await fetch(id)
    if entity is None:
        raise NotFoundError(f"{label} {id} not found")
    return entity


async def require_all[T: HasId](
    fetch: Callable[[list[UUID]], Awaitable[list[T]]],
    ids: Iterable[UUID],
    label: str,
) -> dict[UUID, T]:
    """Fetch entities by ID, in a single query, or raise NotFoundError for the
    first ID not found. Return them by ID, in fetched order."""
    wanted = list(ids)
    found = {entity.id: entity for entity in await fetch(wanted)}
    for id in wanted:
        if id not in found:
            raise NotFoundError(f"{label} {id} not found")
    return found
