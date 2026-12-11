"""Calendar months: the (year, month) keys settlement math runs on, and the
date arithmetic around them."""

import calendar
from collections import defaultdict
from collections.abc import Callable, Iterable
from datetime import date

MAX_MONTH = 12

type MonthKey = tuple[int, int]


def assert_month_key(year: int, month: int) -> None:
    """Reject an out-of-range (year, month) pair. Single source of truth."""
    if year < 1:
        raise ValueError(f"year must be >= 1, got {year}")
    if not 1 <= month <= MAX_MONTH:
        raise ValueError(f"month must be 1-{MAX_MONTH}, got {month}")


def month_of(day: date) -> MonthKey:
    return day.year, day.month


def month_label(year: int, month: int) -> str:
    return f"{calendar.month_name[month]} {year}"


def month_bounds(year: int, month: int) -> tuple[date, date]:
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


def single_month(start: date, end: date) -> MonthKey | None:
    """The month that `start` to `end` spans exactly, else None."""
    key = month_of(start)
    return key if (start, end) == month_bounds(*key) else None


def shift_month(key: MonthKey, months: int) -> MonthKey:
    """The month `months` months after `key` (before it when negative)."""
    year, month = key
    shifted_year, shifted_index = divmod(
        year * MAX_MONTH + month - 1 + months, MAX_MONTH
    )
    return shifted_year, shifted_index + 1


def months_through(start: MonthKey, end: MonthKey) -> tuple[MonthKey, ...]:
    """Every month from `start` through `end`, ascending. Empty when `start`
    is after `end`."""
    months: list[MonthKey] = []
    key = start
    while key <= end:
        months.append(key)
        key = shift_month(key, 1)
    return tuple(months)


def add_months(day: date, months: int) -> date:
    """The same day `months` months later (earlier when negative). A day
    past the end of the target month becomes its last day: January 31
    plus one month is February 28 or 29."""
    year, month = shift_month(month_of(day), months)
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def by_month[T](
    items: Iterable[T], day: Callable[[T], date]
) -> dict[MonthKey, list[T]]:
    """The items grouped by the month of their `day`."""
    groups: dict[MonthKey, list[T]] = defaultdict(list)
    for item in items:
        groups[month_of(day(item))].append(item)
    return groups


def by_month_number[T](
    items: Iterable[T], day: Callable[[T], date]
) -> dict[int, list[T]]:
    """The items grouped by month number, for items of a single year."""
    return {month: rows for (_, month), rows in by_month(items, day).items()}
