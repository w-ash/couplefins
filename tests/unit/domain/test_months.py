from datetime import date

import pytest

from src.domain.months import (
    MonthKey,
    add_months,
    by_month,
    by_month_number,
    month_label,
    month_of,
    shift_month,
    single_month,
)


@pytest.mark.parametrize(
    ("key", "months", "expected"),
    [
        ((2026, 1), 1, (2026, 2)),
        ((2026, 12), 1, (2027, 1)),
        ((2026, 1), -1, (2025, 12)),
        ((2026, 5), 0, (2026, 5)),
        ((2026, 11), 15, (2028, 2)),
    ],
)
def test_shift_month_steps_across_years(
    key: MonthKey, months: int, expected: MonthKey
) -> None:
    assert shift_month(key, months) == expected


@pytest.mark.parametrize(
    ("day", "months", "expected"),
    [
        (date(2026, 1, 15), 1, date(2026, 2, 15)),
        (date(2026, 1, 31), 1, date(2026, 2, 28)),
        (date(2028, 1, 31), 1, date(2028, 2, 29)),
        (date(2026, 11, 30), 3, date(2027, 2, 28)),
        (date(2026, 12, 1), 1, date(2027, 1, 1)),
        (date(2026, 3, 31), -1, date(2026, 2, 28)),
        (date(2026, 5, 1), 0, date(2026, 5, 1)),
    ],
)
def test_add_months_keeps_the_day_or_clamps_to_the_months_end(
    day: date, months: int, expected: date
) -> None:
    assert add_months(day, months) == expected


def test_month_of_and_label() -> None:
    assert month_of(date(2026, 3, 9)) == (2026, 3)
    assert month_label(2026, 3) == "March 2026"


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        (date(2026, 2, 1), date(2026, 2, 28), (2026, 2)),
        (date(2024, 2, 1), date(2024, 2, 29), (2024, 2)),
        (date(2026, 2, 2), date(2026, 2, 28), None),
        (date(2026, 2, 1), date(2026, 2, 27), None),
        (date(2026, 2, 1), date(2026, 3, 31), None),
    ],
)
def test_single_month_is_the_month_spanned_exactly(
    start: date, end: date, expected: MonthKey | None
) -> None:
    assert single_month(start, end) == expected


def test_grouping_by_month_and_by_month_number() -> None:
    days = [date(2026, 1, 5), date(2026, 2, 1), date(2026, 1, 20)]

    assert by_month(days, lambda d: d) == {
        (2026, 1): [date(2026, 1, 5), date(2026, 1, 20)],
        (2026, 2): [date(2026, 2, 1)],
    }
    assert set(by_month_number(days, lambda d: d)) == {1, 2}
