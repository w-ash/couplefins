from collections.abc import Awaitable, Callable, Generator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Concatenate
from uuid import UUID

from src.application.use_cases.auth import Passwords
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.infrastructure.auth.password import hash_password_async, verify_password_async
from src.infrastructure.persistence.database.db_connection import get_session
from src.infrastructure.persistence.repositories.unit_of_work import UnitOfWork

# Argon2 on a worker thread, for every use case that checks or sets a password.
PASSWORDS = Passwords(verify=verify_password_async, hash=hash_password_async)

type UseCase[**P, R] = Callable[Concatenate[UnitOfWorkProtocol, P], Awaitable[R]]


type Touched = dict[tuple[str, UUID], None]

_collector: ContextVar[Touched | None] = ContextVar("home_touched", default=None)


@contextmanager
def collect_touched() -> Generator[Touched]:
    """Collect the (record kind, record id) pairs of the changes every use case run
    inside the block wrote, in the order written. A use case that raises adds none.
    A block inside another also adds its pairs to the outer one."""
    touched: Touched = {}
    outer = _collector.get()
    token = _collector.set(touched)
    try:
        yield touched
    finally:
        _collector.reset(token)
        if outer is not None:
            outer.update(touched)


async def execute_use_case[**P, R](
    use_case: UseCase[P, R], /, *args: P.args, **kwargs: P.kwargs
) -> R:
    """Run a use case in one unit of work. Roll back when it raises."""
    async with get_session() as session, UnitOfWork(session) as uow:
        result = await use_case(uow, *args, **kwargs)
    collector = _collector.get()
    if collector is not None:
        collector.update(uow.changes.touched)
    return result


async def dry_run_use_case[**P, R](
    use_case: UseCase[P, R], /, *args: P.args, **kwargs: P.kwargs
) -> R:
    """Run a use case through every check and every write, then roll it all back:
    what it would do, with nothing kept. A ref it draws stays used."""
    async with get_session() as session, UnitOfWork(session, dry_run=True) as uow:
        return await use_case(uow, *args, **kwargs)
