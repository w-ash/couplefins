from collections.abc import Awaitable, Callable, Iterable
from typing import Protocol
from uuid import UUID

from src.domain.entities.co_owned_asset import CoOwnedAsset
from src.domain.exceptions import NotFoundError, ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


class HasId(Protocol):
    @property
    def id(self) -> UUID: ...


async def require_by_id[T, K](
    fetch: Callable[[K], Awaitable[T | None]], id: K, label: str
) -> T:
    """Fetch an entity by its key or raise NotFoundError."""
    entity = await fetch(id)
    if entity is None:
        raise NotFoundError(f"{label} {id} not found")
    return entity


async def require_deleted(
    delete: Callable[[UUID], Awaitable[bool]], id: UUID, label: str
) -> None:
    """Delete an entity by ID or raise NotFoundError."""
    if not await delete(id):
        raise NotFoundError(f"{label} {id} not found")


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


async def require_asset(uow: UnitOfWorkProtocol) -> CoOwnedAsset:
    """The couple's asset. Raise ValidationError before the home is set up."""
    asset = await uow.co_owned_assets.get_current()
    if asset is None:
        raise ValidationError("Set up the home on the Ownership page first")
    return asset
