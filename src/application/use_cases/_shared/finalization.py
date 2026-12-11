from collections.abc import Iterable
from datetime import datetime
from itertools import starmap

from src.domain.entities.transaction import Transaction
from src.domain.exceptions import PeriodFinalizedError
from src.domain.months import MonthKey, month_label, month_of
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


def months_of(rows: Iterable[Transaction]) -> set[MonthKey]:
    """The month of each row's current date."""
    return {month_of(tx.date) for tx in rows}


async def load_period_status(
    uow: UnitOfWorkProtocol, year: int, month: int
) -> tuple[bool, datetime | None]:
    """Returns (is_finalized, finalized_at) for a period."""
    period = await uow.reconciliation_periods.get_by_period(year, month)
    return (period.is_finalized, period.finalized_at) if period else (False, None)


async def finalized_months(
    uow: UnitOfWorkProtocol, months: Iterable[MonthKey]
) -> set[MonthKey]:
    """The given months that are finalized, in a single query."""
    wanted = set(months)
    if not wanted:
        return set()
    periods = await uow.reconciliation_periods.get_by_periods(wanted)
    return {(p.year, p.month) for p in periods if p.is_finalized}


def finalized_message(months: Iterable[MonthKey]) -> str:
    """Tell which months are finalized and what to do about it."""
    labels = list(starmap(month_label, sorted(months)))
    plural = len(labels) > 1
    return (
        f"{', '.join(labels)} "
        f"{'are' if plural else 'is'} finalized. "
        f"Unfinalize {'them' if plural else 'it'} to make changes."
    )


async def assert_months_open(
    uow: UnitOfWorkProtocol, months: Iterable[MonthKey]
) -> None:
    """Raises PeriodFinalizedError if any of the months is finalized."""
    if finalized := await finalized_months(uow, months):
        raise PeriodFinalizedError(finalized_message(finalized))
