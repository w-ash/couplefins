"""Read API v1: the finance record for an outside reader (`/api/ext/v1`).

Read only. Rows come from the transaction reads module, splits from
`ledger_shares`, and balances and settlements from `GetSettleUpDataUseCase`,
so the API shows the figures the pages show.
"""

from datetime import date
from decimal import Decimal
from uuid import UUID

from attrs import define, field

from src.application.use_cases._shared.command_validators import positive_int
from src.application.use_cases._shared.reconciliation_context import (
    load_reconciliation_context,
)
from src.application.use_cases._shared.settlement_math import LedgerSettlementRecord
from src.application.use_cases._shared.transaction_reads import (
    ANY_TAGS,
    TagFilter,
    fetch_listed_rows,
    ledger_shares,
)
from src.application.use_cases.get_settle_up_data import (
    GetSettleUpDataCommand,
    GetSettleUpDataUseCase,
)
from src.application.use_cases.list_accounts import (
    ListAccountsCommand,
    ListAccountsUseCase,
)
from src.application.use_cases.list_persons import (
    ListPersonsCommand,
    ListPersonsUseCase,
)
from src.domain.categories import build_category_lookup
from src.domain.entities.account import Account
from src.domain.entities.category_group import GroupKind
from src.domain.entities.person import Person
from src.domain.entities.transaction import Transaction
from src.domain.exceptions import ValidationError
from src.domain.ledger import LedgerMonth, LedgerYear, year_row
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol

# The longest window one transactions read covers, counting both ends.
MAX_RANGE_DAYS = 366


@define(frozen=True, slots=True)
class ReadMetaResult:
    persons: list[Person]
    accounts: list[Account]  # by name


@define(slots=True)
class ReadMetaUseCase:
    async def execute(self, uow: UnitOfWorkProtocol) -> ReadMetaResult:
        """The couple and every account, so a reader can name the ids it reads."""
        persons = await ListPersonsUseCase().execute(ListPersonsCommand(), uow)
        accounts = await ListAccountsUseCase().execute(ListAccountsCommand(), uow)
        return ReadMetaResult(persons=persons.persons, accounts=accounts.accounts)


@define(frozen=True, slots=True, kw_only=True)
class ReadTransactionsCommand:
    """A window of at most MAX_RANGE_DAYS days, both ends included.

    Raise ValidationError when `start` is after `end` or the window is longer.
    """

    start: date
    end: date
    account_id: UUID | None = None
    tag_filter: TagFilter = ANY_TAGS

    def __attrs_post_init__(self) -> None:
        if self.start > self.end:
            raise ValidationError("from must be on or before to")
        if (self.end - self.start).days + 1 > MAX_RANGE_DAYS:
            raise ValidationError(
                f"A range covers at most {MAX_RANGE_DAYS} days, both ends included"
            )


@define(frozen=True, slots=True)
class PersonShare:
    """One person's part of a row: percentage, and amount with the row's sign."""

    person_id: UUID
    percentage: int
    amount: Decimal


@define(frozen=True, slots=True)
class LedgerRow:
    """One row as the Read API gives it."""

    transaction: Transaction
    category_group: str | None  # None when the category is not mapped
    group_kind: GroupKind | None
    shares: tuple[PersonShare, ...]  # in the couple's order; empty on stale data
    month_finalized: bool


@define(frozen=True, slots=True)
class ReadTransactionsResult:
    rows: list[LedgerRow]  # by date, then id


@define(slots=True)
class ReadTransactionsUseCase:
    async def execute(
        self, command: ReadTransactionsCommand, uow: UnitOfWorkProtocol
    ) -> ReadTransactionsResult:
        """Every row in the window, transfers and excluded rows included."""
        async with uow:
            ctx = await load_reconciliation_context(uow)
            txs = await fetch_listed_rows(
                uow,
                (command.start, command.end),
                tag_filter=command.tag_filter,
                account_id=command.account_id,
            )
            months = {(tx.date.year, tx.date.month) for tx in txs}
            periods = (
                await uow.reconciliation_periods.get_by_periods(months)
                if months
                else []
            )
            finalized = {(p.year, p.month) for p in periods if p.is_finalized}
            groups = build_category_lookup(ctx.categories, ctx.category_groups)
            rows: list[LedgerRow] = []
            for tx in sorted(txs, key=lambda t: (t.date, str(t.id))):
                split = ledger_shares(tx, ctx)
                group = groups.get(tx.category)
                rows.append(
                    LedgerRow(
                        transaction=tx,
                        category_group=group[1] if group else None,
                        group_kind=ctx.category_kinds.get(tx.category),
                        shares=tuple(
                            PersonShare(pid, split.percentages[pid], split.amounts[pid])
                            for pid in ctx.person_ids
                            if pid in split.percentages
                        ),
                        month_finalized=(tx.date.year, tx.date.month) in finalized,
                    )
                )
            return ReadTransactionsResult(rows=rows)


@define(frozen=True, slots=True)
class ReadLedgerYearCommand:
    year: int = field(validator=positive_int)


@define(frozen=True, slots=True)
class ReadLedgerYearResult:
    """One year of Settle Up, as the page shows it for that year."""

    year: LedgerYear
    months: list[LedgerMonth]  # the year's months with activity, ascending
    # The settlements with a portion in the year, chronological.
    settlements: list[LedgerSettlementRecord]


def _touches(entry: LedgerSettlementRecord, year: int) -> bool:
    return any(p.year == year for p in entry.application.portions)


@define(slots=True)
class ReadLedgerYearUseCase:
    async def execute(
        self, command: ReadLedgerYearCommand, uow: UnitOfWorkProtocol
    ) -> ReadLedgerYearResult:
        """Settle Up's figures for one year, scoped as the page scopes them.

        GetSettleUpData also reads one month's audit; the year's first month
        is asked for and its audit is not used.
        """
        settle_up = await GetSettleUpDataUseCase().execute(
            GetSettleUpDataCommand(year=command.year, month=1), uow
        )
        return ReadLedgerYearResult(
            year=year_row(settle_up.years, command.year),
            months=[m for m in settle_up.months if m.year == command.year],
            settlements=[s for s in settle_up.settlements if _touches(s, command.year)],
        )
