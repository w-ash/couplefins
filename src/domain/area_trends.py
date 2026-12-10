"""Area trends: each area's budget, committed, and forecast over the snapshot dates, and
the band its forecast sits in against its budget.

Bands (a guess to test): within budget; up to 5% over ("watch"); 5% to 10% over
("over"); more than 10% over ("well over"). A forecast at exactly 5% over is "watch".
"""

from decimal import Decimal
from typing import Final, Literal

type Band = Literal["within", "watch", "over", "well_over", "unknown"]

WATCH: Final = Decimal("0.05")
OVER: Final = Decimal("0.10")


def band(budget: Decimal | None, forecast: Decimal | None) -> Band:
    """Where the forecast sits against the budget."""
    if budget is None or forecast is None or budget <= 0:
        return "unknown"
    ratio = (forecast - budget) / budget
    if ratio <= 0:
        return "within"
    if ratio <= WATCH:
        return "watch"
    if ratio <= OVER:
        return "over"
    return "well_over"
