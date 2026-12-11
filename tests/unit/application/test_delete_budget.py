from uuid import UUID

import pytest

from src.application.use_cases.budgets import delete_budget
from src.domain.exceptions import (
    ForbiddenError,
    NotFoundError,
    PeriodFinalizedError,
)
from tests.fixtures.factories import (
    ALICE,
    BOB,
    make_category_group_budget,
    make_reconciliation_period,
)
from tests.fixtures.mocks import make_mock_uow


async def test_deletes_budget_and_commits() -> None:
    uow = make_mock_uow()
    existing = make_category_group_budget()
    uow.category_group_budgets.get_by_id.return_value = existing
    await delete_budget(uow, budget_id=existing.id, person_id=ALICE.id)

    uow.category_group_budgets.delete.assert_called_once_with(existing.id)
    uow.commit.assert_called_once()


async def test_raises_not_found_for_missing_budget() -> None:
    uow = make_mock_uow()
    uow.category_group_budgets.get_by_id.return_value = None

    with pytest.raises(NotFoundError):
        await delete_budget(
            uow,
            budget_id=UUID("00000000-0000-0000-0000-000000000001"),
            person_id=ALICE.id,
        )


async def test_rejects_other_persons_personal_budget() -> None:
    uow = make_mock_uow()
    existing = make_category_group_budget(person_id=ALICE.id)
    uow.category_group_budgets.get_by_id.return_value = existing

    with pytest.raises(ForbiddenError):
        await delete_budget(uow, budget_id=existing.id, person_id=BOB.id)


async def test_allows_deleting_household_budget() -> None:
    """Household budgets (person_id=None) are deletable by anyone."""
    uow = make_mock_uow()
    existing = make_category_group_budget(person_id=None)
    uow.category_group_budgets.get_by_id.return_value = existing
    await delete_budget(uow, budget_id=existing.id, person_id=ALICE.id)

    uow.category_group_budgets.delete.assert_called_once_with(existing.id)


async def test_finalized_period_raises() -> None:
    existing = make_category_group_budget(year=2026, month=1)
    uow = make_mock_uow()
    uow.category_group_budgets.get_by_id.return_value = existing
    uow.reconciliation_periods.get_by_periods.return_value = [
        make_reconciliation_period(year=2026, month=1, is_finalized=True)
    ]
    with pytest.raises(PeriodFinalizedError):
        await delete_budget(uow, budget_id=existing.id, person_id=UUID(int=1))
    uow.category_group_budgets.delete.assert_not_called()
