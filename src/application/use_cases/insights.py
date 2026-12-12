from datetime import date
from uuid import UUID

from attrs import define, field
from attrs.validators import optional

from src.application.use_cases._shared.command_validators import (
    PersonScope,
    month_range,
    require_person_for_personal_scope,
)
from src.application.use_cases._shared.household_clock import household_date
from src.application.use_cases._shared.reconciliation_context import (
    load_reconciliation_context,
)
from src.application.use_cases._shared.transaction_reads import (
    fetch_year_spending_rows,
    resolve_period,
)
from src.application.use_cases._shared.upload_status import (
    UploadStatus,
    load_upload_statuses,
)
from src.domain.categories import build_category_lookup
from src.domain.entities.person import Person
from src.domain.insights import (
    CategoryComparison,
    GroupComparison,
    MonthlyGroupSpending,
    SpendingFlow,
    SpendingTrends,
    compute_category_comparisons,
    compute_comparison_cards,
    compute_spending_flow,
    compute_spending_trends,
)
from src.domain.months import month_bounds
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.validators import positive


@define(frozen=True, slots=True)
class GetSpendingTrendsCommand:
    year: int | None = field(default=None, validator=optional(positive))
    month: int | None = field(default=None, validator=optional(month_range))
    comparison_year: int | None = field(default=None, validator=optional(positive))
    with_comparison: bool = True
    scope: PersonScope = "household"
    person_id: UUID | None = None

    def __attrs_post_init__(self) -> None:
        require_person_for_personal_scope(self.scope, self.person_id)


@define(frozen=True, slots=True)
class GetSpendingTrendsResult:
    year: int
    month: int
    trends: SpendingTrends
    comparison_cards: list[GroupComparison]
    category_comparisons: list[CategoryComparison]
    month_flow: SpendingFlow
    ytd_flow: SpendingFlow
    persons: list[Person]
    # Each partner's uploads with a row in the month: a month missing one is
    # not complete, so its comparisons mislead.
    upload_statuses: list[UploadStatus]
    comparison_monthly_group_spending: list[MonthlyGroupSpending] = field(factory=list)


async def get_spending_trends(
    uow: UnitOfWorkProtocol,
    command: GetSpendingTrendsCommand,
    *,
    today: date | None = None,
) -> GetSpendingTrendsResult:
    """The spending trends of a year, with the month and a comparison year. With no
    month named, it opens on the latest month with spending, else on `today`'s month
    (the household's today when None)."""
    ctx = await load_reconciliation_context(uow)
    # Resolve before fetching: the row fetch needs the resolved year.
    year, target_month = await resolve_period(
        uow,
        ctx,
        command.year,
        command.month,
        today=today or household_date(),
    )
    # Year to date ends at the month being viewed, in every year —
    # the label says "Jan-Mar", and Budget and Dashboard bound their
    # YTD the same way. December gives the whole year.
    through_month = target_month
    year_txs = await fetch_year_spending_rows(uow, year, command.scope, ctx)
    category_lookup = build_category_lookup(ctx.categories, ctx.category_groups)

    trends = compute_spending_trends(
        year_txs,
        category_lookup,
        year,
        through_month=through_month,
        person_id=command.person_id,
        person_ids=ctx.person_ids,
    )

    comparison_cards = compute_comparison_cards(
        year_txs,
        category_lookup,
        target_month,
        person_id=command.person_id,
        person_ids=ctx.person_ids,
    )
    category_comparisons = compute_category_comparisons(
        year_txs,
        category_lookup,
        target_month,
        person_id=command.person_id,
        person_ids=ctx.person_ids,
    )

    # Both flows come from the rows already fetched; the YTD window
    # ends at `through_month`, so its cells sum to the YTD summaries.
    month_flow = compute_spending_flow(
        year_txs,
        category_lookup,
        person_id=command.person_id,
        person_ids=ctx.person_ids,
        months={target_month},
    )
    ytd_flow = compute_spending_flow(
        year_txs,
        category_lookup,
        person_id=command.person_id,
        person_ids=ctx.person_ids,
        months=range(1, through_month + 1),
    )

    # Every view compares against the year before the resolved one
    # unless the caller names a different one — the rule lives here
    # alone, so the chart's dotted series is always year - 1. A caller
    # that does not plot it (the chat tool) skips the second year.
    comparison: list[MonthlyGroupSpending] = []
    if command.with_comparison:
        comparison_year = command.comparison_year or year - 1
        comp_txs = await fetch_year_spending_rows(
            uow, comparison_year, command.scope, ctx
        )
        comparison = compute_spending_trends(
            comp_txs,
            category_lookup,
            comparison_year,
            person_id=command.person_id,
            person_ids=ctx.person_ids,
        ).monthly_group_spending

    return GetSpendingTrendsResult(
        year=year,
        month=target_month,
        trends=trends,
        comparison_cards=comparison_cards,
        category_comparisons=category_comparisons,
        month_flow=month_flow,
        ytd_flow=ytd_flow,
        persons=ctx.persons,
        upload_statuses=await load_upload_statuses(
            uow, ctx, month_bounds(year, target_month)
        ),
        comparison_monthly_group_spending=comparison,
    )
