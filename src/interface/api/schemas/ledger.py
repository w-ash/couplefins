from src.domain.ledger import MonthSettlementStatus
from src.interface.api.schemas.reconciliation import (
    MonthSpanResponse,
    OwedAmountResponse,
)
from src.interface.api.schemas.types import Response


class LedgerMonthResponse(Response):
    """One month, fully precomputed: charged, paid, balance, status."""

    year: int
    month: int
    charged: OwedAmountResponse | None  # net of the month's charges' shares
    paid: OwedAmountResponse | None  # payments applied to this month
    balance: OwedAmountResponse | None  # charged - paid; None means settled
    status: MonthSettlementStatus
    # True when the balance direction differs from its year's — the UI names
    # the person only on such rows.
    runs_against_year: bool


class LedgerYearResponse(Response):
    """One calendar year's totals — rendered as-is by both settlement cards."""

    year: int
    charged: OwedAmountResponse | None
    paid: OwedAmountResponse | None
    balance: OwedAmountResponse | None
    span: MonthSpanResponse | None  # (oldest, newest) charged month
