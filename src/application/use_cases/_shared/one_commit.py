"""Several writes in one transaction, kept all together or not at all."""

from typing import cast

from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


class _OneCommit:
    """The unit of work with each write's commit held back."""

    def __init__(self, uow: UnitOfWorkProtocol) -> None:
        self._uow = uow

    def __getattr__(self, name: str) -> object:
        return cast(object, getattr(self._uow, name))

    async def commit(self) -> None:
        """Commit nothing: the caller commits once, at the end."""


def one_commit(uow: UnitOfWorkProtocol) -> UnitOfWorkProtocol:
    """``uow`` for writes that each commit, so that none is kept until the caller
    commits ``uow`` itself; an error before then keeps none."""
    return cast(UnitOfWorkProtocol, _OneCommit(uow))
