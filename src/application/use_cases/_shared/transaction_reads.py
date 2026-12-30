"""The only place use cases read transaction lists.

Each function names the rows it returns. Where rows feed money math, the
transfer rule (`exclude_non_spending`) is applied here, once, so a use case
cannot forget it. A grep gate in tests/unit/application/test_transaction_reads.py
forbids list reads on `uow.transactions` anywhere else under src/application.
"""

from collections.abc import Iterable, Mapping
from datetime import date
from decimal import Decimal
from uuid import UUID

from attrs import define
from structlog.stdlib import get_logger

from src.application.use_cases._shared.command_validators import Scope
from src.application.use_cases._shared.reconciliation_context import (
    ReconciliationContext,
)
from src.domain.constants import ADVANCE_TAG, LOAN_TAG_PREFIX, SHARE_TAG_PREFIX
from src.domain.entities.category_group import is_spending_kind
from src.domain.entities.transaction import Transaction
from src.domain.exceptions import InvariantViolationError, ValidationError
from src.domain.filters import (
    depositor_of,
    exclude_non_spending,
    is_advance_row,
    is_repayment_row,
    row_kind,
)
from src.domain.months import month_of
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.splits import (
    owner_shares,
    person_share,
    share_amounts,
    signed_share_amounts,
)
from src.domain.tags import has_tag_prefix, is_tag_namespace

logger = get_logger()

type DateWindow = tuple[date, date]


@define(frozen=True, slots=True, kw_only=True)
class TagFilter:
    """The tags a read row must carry: every one of `tags`, and a tag in
    the `prefix` namespace (such as `line:`). None sets no condition.

    Raise ValidationError when `prefix` is not a tag namespace, so a bad
    query parameter is a 422 and a bad tool input is a tool error.
    """

    tags: tuple[str, ...] | None = None
    prefix: str | None = None

    def __attrs_post_init__(self) -> None:
        if self.prefix is not None and not is_tag_namespace(self.prefix):
            raise ValidationError(
                "tag_prefix must be a tag namespace such as 'line:', "
                f"got {self.prefix!r}"
            )

    def apply_prefix(self, rows: list[Transaction]) -> list[Transaction]:
        """The rows with a tag in the prefix namespace. The database checks
        `tags`, as the GIN index on tags backs containment only. The prefix
        is checked here, in memory, on purpose: a month window holds about
        100-200 rows."""
        if self.prefix is None:
            return rows
        prefix = self.prefix
        return [tx for tx in rows if has_tag_prefix(tx.tags, prefix)]


ANY_TAGS = TagFilter()


@define(frozen=True, slots=True)
class ScopedRows:
    """One fetch, two views. `listed` keeps transfer rows (the Transactions
    page shows them with a badge); `spending` drops them for the math."""

    listed: list[Transaction]
    spending: list[Transaction]


async def fetch_year_spending_rows(
    uow: UnitOfWorkProtocol, year: int, scope: Scope, ctx: ReconciliationContext
) -> list[Transaction]:
    """A year's rows for a spending page. Household scope needs only
    household rows; a person's lens (and "all") also reads personal and
    spotted rows, so it takes the whole year."""
    if scope == "household":
        txs = await uow.transactions.get_household_by_year(year)
    else:
        txs = await uow.transactions.get_by_year(year)
    return exclude_non_spending(txs, ctx.non_spending_categories)


async def fetch_all_settlement_rows(
    uow: UnitOfWorkProtocol, ctx: ReconciliationContext
) -> list[Transaction]:
    """Every settlement-relevant row, all time — the ledger's input."""
    return exclude_non_spending(
        await uow.transactions.get_all_settlement_relevant(),
        ctx.non_spending_categories,
    )


async def fetch_settlement_rows(
    uow: UnitOfWorkProtocol,
    ctx: ReconciliationContext,
    window: DateWindow,
    *,
    tag_filter: TagFilter = ANY_TAGS,
) -> list[Transaction]:
    """Settlement-relevant rows in a date window."""
    start, end = window
    rows = await uow.transactions.get_settlement_relevant_by_date_range(
        start, end, tags=tag_filter.tags
    )
    return exclude_non_spending(
        tag_filter.apply_prefix(rows), ctx.non_spending_categories
    )


async def fetch_scoped_rows(
    uow: UnitOfWorkProtocol,
    ctx: ReconciliationContext,
    window: DateWindow,
    scope: Scope,
    person_id: UUID | None = None,
    *,
    tag_filter: TagFilter = ANY_TAGS,
) -> ScopedRows:
    """Rows for a scoped list page. Personal = every row where the person's
    share is positive (`PersonalLens`): their share of household splits,
    their own personal rows, and what their partner spotted for them — so
    the list sums to the Insights and Dashboard "my spending" figure.
    "all" with a person = household rows plus that person's own personal rows."""
    start, end = window
    tags = tag_filter.tags
    if scope == "personal" and person_id is not None:
        window_txs = await uow.transactions.get_by_date_range(start, end, tags=tags)
        listed = [
            tx for tx in window_txs if person_share(tx, person_id, ctx.person_ids) > 0
        ]
    elif scope == "all" and person_id is not None:
        household_txs = await uow.transactions.get_household_by_date_range(
            start, end, tags=tags
        )
        person_txs = await uow.transactions.get_by_person_and_date_range(
            person_id, start, end, tags=tags
        )
        household_ids = {tx.id for tx in household_txs}
        listed = household_txs + [
            tx for tx in person_txs if not tx.household and tx.id not in household_ids
        ]
    else:
        listed = await uow.transactions.get_household_by_date_range(
            start, end, tags=tags
        )
    listed = tag_filter.apply_prefix(listed)
    return ScopedRows(
        listed=listed,
        spending=exclude_non_spending(listed, ctx.non_spending_categories),
    )


async def fetch_latest_spending_month(
    uow: UnitOfWorkProtocol, ctx: ReconciliationContext, year: int | None = None
) -> tuple[int, int] | None:
    """(year, month) of the newest household spending row, within `year` when
    given, or None. Transfer rows are excluded so a card payment cannot point
    at an empty month."""
    latest = await uow.transactions.get_latest_household_transaction_date(
        excluding_categories=ctx.non_spending_categories, year=year
    )
    return month_of(latest) if latest else None


async def resolve_period(
    uow: UnitOfWorkProtocol,
    ctx: ReconciliationContext,
    year: int | None,
    month: int | None,
    *,
    today: date,
) -> tuple[int, int]:
    """The (year, month) a spending page reports on. An explicit month always
    wins; otherwise the page opens on the latest month with household
    spending — within the named year, or the newest month overall when no
    year is named — and on `today`'s month when there is none.
    Household-anchored on purpose: Settle Up and Transactions reach the same
    anchor through `fetch_latest_spending_month`, so every page opens on the
    same month."""
    if year is not None and month is not None:
        return year, month
    anchor = await fetch_latest_spending_month(uow, ctx, year) or (
        year or today.year,
        today.month,
    )
    return anchor[0], month or anchor[1]


async def fetch_listed_rows(
    uow: UnitOfWorkProtocol,
    window: DateWindow,
    *,
    tag_filter: TagFilter = ANY_TAGS,
    account_id: UUID | None = None,
) -> list[Transaction]:
    """Every row in a window, transfers included, in one account when
    `account_id` is given. For the All list and the Read API — takes no
    context so it cannot be "fixed" by accident. The account is checked in
    memory, as the tag prefix is: a window holds at most a year of rows."""
    start, end = window
    rows = tag_filter.apply_prefix(
        await uow.transactions.get_by_date_range(start, end, tags=tag_filter.tags)
    )
    if account_id is None:
        return rows
    return [tx for tx in rows if tx.account_id == account_id]


async def fetch_payer_rows(
    uow: UnitOfWorkProtocol, window: DateWindow
) -> list[Transaction]:
    """Every row with a payer in a window, transfers included. For
    settlement-candidate search: Venmo legs live in the Transfer group, and
    a joint account's row is never a leg."""
    start, end = window
    return await uow.transactions.get_by_date_range(start, end, payer_only=True)


async def fetch_account_rows(
    uow: UnitOfWorkProtocol, account_ids: list[UUID]
) -> list[Transaction]:
    """Every row in the given accounts, at any date, transfers included. For
    moving rows between accounts, and for listing a hand-entered account's
    rows."""
    return await uow.transactions.get_by_account_ids(account_ids)


async def fetch_labelled_rows(
    uow: UnitOfWorkProtocol, prefix: str
) -> list[Transaction]:
    """Every row with a tag that starts with `prefix` (a namespace such as
    `loan:`, or one tag such as `loan:mortgage`, which `loan:mortgage-2`
    also starts with), from any account, at any date, transfers included."""
    return await uow.transactions.get_by_tag_prefixes((prefix,))


@define(frozen=True, slots=True)
class HouseRows:
    """The rows of the House figures, dated through one day."""

    joint: list[Transaction]  # every row of the joint accounts
    shares: list[Transaction]  # every `share:` row, from any account
    loans: list[Transaction]  # every `loan:` row, from any account
    advances: list[Transaction]  # every advance, from any personal account


async def fetch_house_rows(
    uow: UnitOfWorkProtocol,
    joint_account_ids: list[UUID],
    through: date,
    *,
    with_asset: bool,
) -> HouseRows:
    """Every row of the joint accounts, every advance (`is_advance_row`),
    and, `with_asset`, every `share:` and `loan:` row but repayments, dated
    through `through`, transfers included. Each row is read once: the labelled
    rows outside the joint accounts are read apart, in one query, and the
    joint ones come from the joint rows.

    Pots, owner funds, and the activity list need every joint row. The share
    and loan rows are deliberately not filtered by `exclude_non_spending`,
    nor by exclusion or settlement: the tag is the only lever
    (`src/domain/capital.py`, `src/domain/loans.py`), and a closing wire or
    a loan paydown is often in a transfer-kind category.
    """
    in_joint = await uow.transactions.get_by_account_ids(joint_account_ids)
    labels = (SHARE_TAG_PREFIX, LOAN_TAG_PREFIX) if with_asset else ()
    outside = await uow.transactions.get_by_tag_prefixes(
        (ADVANCE_TAG, *labels), excluding_account_ids=joint_account_ids
    )
    joint_ids = set(joint_account_ids)
    joint: list[Transaction] = []
    shares: list[Transaction] = []
    loans: list[Transaction] = []
    advances: list[Transaction] = []
    for tx in (*in_joint, *outside):
        if tx.date > through:
            continue
        if tx.account_id in joint_ids:
            joint.append(tx)
        if is_repayment_row(tx):
            # The advance it repays carries the credit or the loan payment.
            continue
        if is_advance_row(tx):
            advances.append(tx)
        if with_asset and has_tag_prefix(tx.tags, SHARE_TAG_PREFIX):
            shares.append(tx)
        if with_asset and has_tag_prefix(tx.tags, LOAN_TAG_PREFIX):
            loans.append(tx)
    return HouseRows(joint=joint, shares=shares, loans=loans, advances=advances)


@define(frozen=True, slots=True)
class TransactionShares:
    """One row's split: each person's percentage and unsigned amount.

    Empty when the row has none: a transfer- or income-kind row (unless it
    is a joint deposit, which is its depositor's), or a row whose payer or
    owners are not the couple.
    """

    percentages: Mapping[UUID, int]
    amounts: Mapping[UUID, Decimal]


NO_SHARES = TransactionShares(percentages={}, amounts={})


def _resolve_shares(
    tx: Transaction, ctx: ReconciliationContext, *, signed: bool
) -> TransactionShares:
    """The row's split, or NO_SHARES when its payer or owners are not the
    couple (stale data): that logs a warning instead of failing the read."""
    person_ids = ctx.person_ids
    amounts_of = signed_share_amounts if signed else share_amounts
    try:
        return TransactionShares(
            percentages=owner_shares(tx, person_ids),
            amounts=amounts_of(tx, person_ids),
        )
    except InvariantViolationError as e:
        logger.warning(
            "transaction_shares_unresolved", transaction_id=str(tx.id), error=str(e)
        )
        return NO_SHARES


def row_shares(tx: Transaction, ctx: ReconciliationContext) -> TransactionShares:
    """The row's split as the pages list it, or NO_SHARES (see
    TransactionShares). Amounts are unsigned."""
    kind = row_kind(tx, ctx.category_kinds)
    if kind is not None and not is_spending_kind(kind) and depositor_of(tx) is None:
        return NO_SHARES
    return _resolve_shares(tx, ctx, signed=False)


def ledger_shares(tx: Transaction, ctx: ReconciliationContext) -> TransactionShares:
    """The row's stored split whatever its category kind, for the Read API.

    Each amount has the row's sign, so the amounts sum to the row's amount
    and the percentages to 100. NO_SHARES only on stale data, as in
    `row_shares`. A transfer or income row keeps its split here; a reader
    leaves it out of spending by its group kind.
    """
    return _resolve_shares(tx, ctx, signed=True)


def with_shares(
    rows: Iterable[Transaction], ctx: ReconciliationContext
) -> dict[UUID, TransactionShares]:
    """Each row's split, by row id."""
    return {tx.id: row_shares(tx, ctx) for tx in rows}
