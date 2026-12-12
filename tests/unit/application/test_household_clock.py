"""The household's "today", in its time zone: 20:00 on Aug 31 in the example zone is
already Sep 1 in UTC, and every read and write that depends on the day takes Aug 31."""

from datetime import UTC, date, datetime
from decimal import Decimal

from src.application.use_cases._shared.household_clock import (
    day_start,
    household_date,
    household_time,
)
from src.application.use_cases._shared.settlement_records import (
    allocate_and_save_portions,
)
from src.application.use_cases.budgets import (
    GetBudgetOverviewCommand,
    get_budget_overview,
)
from src.application.use_cases.house import get_house
from src.application.use_cases.insights import (
    GetSpendingTrendsCommand,
    get_spending_trends,
)
from src.application.use_cases.loans import (
    AddLoanPaymentObligationsCommand,
    add_loan_payment_obligations,
)
from src.domain.entities.settlement_portion import SettlementPortion
from src.domain.service_tokens import expiry
from tests.fixtures.factories import (
    ALICE,
    BOB,
    make_co_owned_asset,
    make_loan,
    make_obligation,
    make_settlement,
)
from tests.fixtures.mocks import make_mock_uow

AUG_31 = date(2026, 8, 31)
ASSET = make_co_owned_asset()


def test_today_is_the_households_date(household_evening: datetime) -> None:
    assert household_evening.date() == date(2026, 9, 1)
    assert household_date() == AUG_31
    assert day_start(date(2026, 9, 1)) == datetime(2026, 9, 1, 5, tzinfo=UTC)


async def test_an_obligation_due_today_is_due_on_the_house_page(
    household_evening: datetime,
) -> None:
    uow = make_mock_uow(persons=[ALICE, BOB])
    uow.co_owned_assets.get_current.return_value = ASSET
    uow.obligations.get_by_asset_id.return_value = [
        make_obligation(asset_id=ASSET.id, due_on=AUG_31)
    ]

    figures = (await get_house(uow)).figures

    assert figures.as_of == AUG_31
    assert [o.status for o in figures.upcoming] == ["due"]


async def test_next_payments_start_in_the_households_month(
    household_evening: datetime,
) -> None:
    loan = make_loan(asset_id=ASSET.id, first_due_on=date(2026, 1, 31))
    uow = make_mock_uow()
    uow.loans.get_by_id.return_value = loan
    uow.obligations.get_by_loan_id.return_value = []

    added = await add_loan_payment_obligations(
        uow, AddLoanPaymentObligationsCommand(loan_id=loan.id, months=1)
    )

    assert [o.due_on for o in added] == [AUG_31]


async def test_a_payment_with_no_months_covers_the_households_month(
    household_evening: datetime,
) -> None:
    settlement = make_settlement(
        amount=Decimal("40.00"),
        from_person_id=BOB.id,
        to_person_id=ALICE.id,
        settled_at=household_evening,
    )
    uow = make_mock_uow()

    await allocate_and_save_portions(uow, settlement, [], [])

    [saved] = uow.settlement_portions.save_batch.call_args.args[0]
    assert isinstance(saved, SettlementPortion)
    assert (saved.year, saved.month) == (2026, 8)


def test_a_token_dated_to_expire_ends_at_the_households_midnight(
    household_evening: datetime,
) -> None:
    ends = expiry(date(2026, 9, 2), household_time(household_evening))

    assert ends.tzinfo == UTC
    assert (ends.date(), ends.hour) == (date(2026, 9, 3), 4)


async def test_budget_and_insights_open_on_the_households_month(
    household_evening: datetime,
) -> None:
    uow = make_mock_uow()
    uow.category_group_budgets.get_by_year.return_value = []
    uow.category_group_budgets.get_all.return_value = []

    budget = await get_budget_overview(uow, GetBudgetOverviewCommand())
    trends = await get_spending_trends(uow, GetSpendingTrendsCommand())

    assert (budget.overview.year, budget.overview.month) == (2026, 8)
    assert (trends.year, trends.month) == (2026, 8)
