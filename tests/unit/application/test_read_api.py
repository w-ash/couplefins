from datetime import date
from decimal import Decimal

import pytest

from src.application.use_cases.read_api import (
    PersonShare,
    ReadTransactionsCommand,
    ReadTransactionsUseCase,
)
from src.domain.exceptions import ValidationError
from tests.fixtures.factories import (
    ALICE,
    BOB,
    make_category,
    make_category_group,
    make_reconciliation_period,
    make_transaction,
)
from tests.fixtures.mocks import make_mock_uow


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (date(2024, 1, 1), date(2024, 12, 31)),  # 366 days, both ends included
        (date(2026, 1, 1), date(2026, 1, 1)),
    ],
)
def test_a_window_of_up_to_366_days_is_accepted(start: date, end: date) -> None:
    ReadTransactionsCommand(start=start, end=end)


@pytest.mark.parametrize(
    ("start", "end", "message"),
    [
        (date(2024, 1, 1), date(2025, 1, 1), "at most 366 days"),
        (date(2026, 2, 1), date(2026, 1, 31), "on or before"),
    ],
)
def test_a_longer_or_backward_window_is_refused(
    start: date, end: date, message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        ReadTransactionsCommand(start=start, end=end)


async def test_rows_name_their_group_month_status_and_shares_in_couple_order() -> None:
    group = make_category_group(name="Food & Dining")
    category = make_category(name="Dining Out", group_id=group.id)
    uow = make_mock_uow()
    uow.persons.get_all.return_value = [ALICE, BOB]
    uow.categories.get_all.return_value = [category]
    uow.category_groups.get_all.return_value = [group]
    late = make_transaction(
        date=date(2026, 2, 3), payer_person_id=BOB.id, amount=Decimal("-10.00")
    )
    early = make_transaction(
        date=date(2026, 1, 9), category="Unmapped", payer_person_id=BOB.id
    )
    uow.transactions.get_by_date_range.return_value = [late, early]
    uow.reconciliation_periods.get_by_periods.return_value = [
        make_reconciliation_period(year=2026, month=1, is_finalized=True)
    ]

    result = await ReadTransactionsUseCase().execute(
        ReadTransactionsCommand(start=date(2026, 1, 1), end=date(2026, 2, 28)), uow
    )

    first, second = result.rows
    assert first.transaction is early
    assert (first.category_group, first.group_kind, first.month_finalized) == (
        None,
        None,
        True,
    )
    assert (second.category_group, second.group_kind, second.month_finalized) == (
        "Food & Dining",
        "expense",
        False,
    )
    assert second.shares == (
        PersonShare(ALICE.id, 50, Decimal("-5.00")),
        PersonShare(BOB.id, 50, Decimal("-5.00")),
    )
