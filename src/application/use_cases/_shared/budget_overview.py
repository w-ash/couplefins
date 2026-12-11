from uuid import UUID

from src.application.use_cases._shared.reconciliation_context import (
    ReconciliationContext,
)
from src.domain.budget import (
    BudgetOverview,
    BudgetOverviewInputs,
    compute_budget_overview,
)
from src.domain.categories import build_category_lookup
from src.domain.entities.category_group_budget import CategoryGroupBudget
from src.domain.entities.transaction import Transaction
from src.domain.months import MonthKey
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.spending_lens import SpendingLens


async def load_budget_overview(
    uow: UnitOfWorkProtocol,
    ctx: ReconciliationContext,
    period: MonthKey,
    owner: UUID | None,
    lens: SpendingLens,
    year_txs: list[Transaction],
) -> tuple[BudgetOverview, list[CategoryGroupBudget]]:
    """The month's budget status under the lens, from the year's rows, and the
    month's budgets. `owner` names a person's own budgets; None, the household's."""
    year, month = period
    year_budgets = await uow.category_group_budgets.get_by_year(year, owner)
    month_budgets = [b for b in year_budgets if b.month == month]
    overview = compute_budget_overview(
        BudgetOverviewInputs(
            month_budgets,
            year_budgets,
            year_txs,
            build_category_lookup(ctx.categories, ctx.category_groups),
            ctx.category_groups,
            year,
            month,
        ),
        lens,
    )
    return overview, month_budgets
