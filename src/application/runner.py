from collections.abc import Awaitable, Callable
from typing import Concatenate

from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.infrastructure.persistence.database.db_connection import get_session
from src.infrastructure.persistence.repositories.unit_of_work import UnitOfWork


async def execute_use_case[**P, R](
    use_case: Callable[Concatenate[UnitOfWorkProtocol, P], Awaitable[R]],
    /,
    *args: P.args,
    **kwargs: P.kwargs,
) -> R:
    """Run a use case in one unit of work. Roll back when it raises."""
    async with get_session() as session, UnitOfWork(session) as uow:
        return await use_case(uow, *args, **kwargs)
