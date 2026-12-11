from datetime import UTC, datetime

import pytest

from src.application.use_cases._shared.finalization import (
    assert_months_open,
    finalized_message,
    finalized_months,
)
from src.domain.exceptions import PeriodFinalizedError
from tests.fixtures.factories import make_reconciliation_period
from tests.fixtures.mocks import make_mock_uow

_JAN_FEB = [(2026, 1), (2026, 2)]


def _finalized(month: int):
    return make_reconciliation_period(
        month=month, is_finalized=True, finalized_at=datetime.now(UTC)
    )


async def test_passes_when_all_open() -> None:
    uow = make_mock_uow()
    uow.reconciliation_periods.get_by_periods.return_value = [
        make_reconciliation_period(month=1, is_finalized=False),
        make_reconciliation_period(month=2, is_finalized=False),
    ]
    await assert_months_open(uow, _JAN_FEB)


async def test_passes_when_no_periods_exist() -> None:
    uow = make_mock_uow()
    uow.reconciliation_periods.get_by_periods.return_value = []
    await assert_months_open(uow, _JAN_FEB)


async def test_no_months_make_no_query() -> None:
    uow = make_mock_uow()
    assert await finalized_months(uow, []) == set()
    uow.reconciliation_periods.get_by_periods.assert_not_called()


async def test_raises_naming_the_finalized_month() -> None:
    uow = make_mock_uow()
    uow.reconciliation_periods.get_by_periods.return_value = [
        make_reconciliation_period(month=1, is_finalized=False),
        _finalized(2),
    ]
    with pytest.raises(
        PeriodFinalizedError,
        match="February 2026 is finalized\\. Unfinalize it to make changes\\.",
    ):
        await assert_months_open(uow, _JAN_FEB)


async def test_finalized_months_returns_only_the_finalized() -> None:
    uow = make_mock_uow()
    uow.reconciliation_periods.get_by_periods.return_value = [
        make_reconciliation_period(month=1, is_finalized=False),
        _finalized(2),
    ]
    assert await finalized_months(uow, _JAN_FEB) == {(2026, 2)}


def test_message_pluralizes_for_several_months() -> None:
    assert finalized_message({(2026, 3), (2026, 2)}) == (
        "February 2026, March 2026 are finalized. Unfinalize them to make changes."
    )
