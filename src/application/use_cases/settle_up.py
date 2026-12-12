from datetime import date, datetime

from attrs import define, field

from src.application.use_cases._shared.command_validators import (
    month_range,
)
from src.application.use_cases._shared.finalization import load_period_status
from src.application.use_cases._shared.household_clock import household_date
from src.application.use_cases._shared.reconciliation_context import (
    load_reconciliation_context,
)
from src.application.use_cases._shared.settlement_math import (
    LedgerSettlementRecord,
    load_settlement_ledger,
)
from src.application.use_cases._shared.transaction_reads import (
    fetch_latest_spending_month,
)
from src.application.use_cases._shared.upload_status import (
    UploadStatus,
    load_upload_statuses,
)
from src.domain.categories import find_all_unmapped_categories
from src.domain.entities.category import Category
from src.domain.entities.person import Person
from src.domain.entities.transaction import Transaction
from src.domain.ledger import LedgerMonth, LedgerYear, year_row
from src.domain.months import month_bounds
from src.domain.reconciliation import (
    PayerGroupSummary,
    PayerSplitSummary,
    SettlementResult,
    compute_payer_group_summaries,
    compute_payer_split_summaries,
    reconcile,
)
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.validators import positive


@define(frozen=True, slots=True)
class GetSettleUpDataCommand:
    year: int = field(validator=positive)
    month: int = field(validator=month_range)


@define(frozen=True, slots=True)
class GetSettleUpDataResult:
    """Every Settle Up number, precomputed — the UI renders, never derives.

    ``years``/``months`` carry the whole ledger; the client scopes them to
    its selected year by the ``year`` field, no arithmetic involved.
    """

    year: int
    month: int
    years: list[LedgerYear]  # ascending; every activity year + current
    months: list[LedgerMonth]  # chronological ascending, all years
    settlements: list[LedgerSettlementRecord]  # chronological ascending
    upload_statuses: list[UploadStatus]
    persons: list[Person]
    is_finalized: bool
    finalized_at: datetime | None
    transaction_count: int
    latest_transaction_month: tuple[int, int] | None
    finalization_warnings: list[str]
    payer_splits: list[PayerSplitSummary]
    payer_group_splits: list[PayerGroupSummary]


def _pad_years(years: list[LedgerYear], ensure: set[int]) -> list[LedgerYear]:
    """Engine years plus empty rows for years the page must offer anyway."""
    wanted = {row.year for row in years} | ensure
    return [year_row(years, year) for year in sorted(wanted)]


def _build_finalization_warnings(
    is_finalized: bool,
    upload_statuses: list[UploadStatus],
    year: int,
    year_balance: SettlementResult | None,
    transactions: list[Transaction],
    categories: list[Category],
) -> list[str]:
    if is_finalized:
        return []
    warnings: list[str] = []
    warnings.extend(
        f"No upload from {us.person_name}"
        for us in upload_statuses
        if not us.has_uploaded
    )
    if year_balance is not None:
        warnings.append(f"Outstanding balance of ${year_balance.amount:,.2f} in {year}")
    tx_categories = {tx.category for tx in transactions}
    unmapped = find_all_unmapped_categories(categories, tx_categories)
    if unmapped:
        warnings.append(f"{len(unmapped)} unmapped categories")
    return warnings


async def get_settle_up_data(
    uow: UnitOfWorkProtocol,
    command: GetSettleUpDataCommand,
    *,
    today: date | None = None,
) -> GetSettleUpDataResult:
    """The Settle Up page for one month: every year's balance, the settlements, and the
    month's audit. `today` (the household's today when None) gives the current year."""
    ctx = await load_reconciliation_context(uow)

    bundle = await load_settlement_ledger(uow, ctx)
    # The month's audit, scoped from the rows the ledger was computed from.
    start, end = window = month_bounds(command.year, command.month)
    transactions = [tx for tx in bundle.transactions if start <= tx.date <= end]
    summary = reconcile(
        transactions,
        ctx.persons,
        ctx.categories,
        ctx.category_groups,
        start_date=start,
        end_date=end,
    )
    upload_statuses = await load_upload_statuses(uow, ctx, window)

    years = _pad_years(
        list(bundle.ledger.years),
        {command.year, (today or household_date()).year},
    )
    # _pad_years guarantees the selected year is present.
    selected_year = year_row(years, command.year)

    is_finalized, finalized_at = await load_period_status(
        uow, command.year, command.month
    )

    # Scoped to the month's own year — locking a month answers for
    # that year's balance, not an all-time figure.
    warnings = _build_finalization_warnings(
        is_finalized,
        upload_statuses,
        command.year,
        selected_year.balance,
        transactions,
        ctx.categories,
    )

    return GetSettleUpDataResult(
        year=command.year,
        month=command.month,
        years=years,
        months=list(bundle.ledger.months),
        settlements=bundle.records,
        upload_statuses=upload_statuses,
        persons=ctx.persons,
        is_finalized=is_finalized,
        finalized_at=finalized_at,
        transaction_count=summary.transaction_count,
        latest_transaction_month=await fetch_latest_spending_month(uow, ctx),
        finalization_warnings=warnings,
        payer_splits=compute_payer_split_summaries(
            summary.split_transactions, ctx.person_ids
        ),
        payer_group_splits=compute_payer_group_summaries(
            summary.split_transactions, ctx.person_ids, summary.category_lookup
        ),
    )
