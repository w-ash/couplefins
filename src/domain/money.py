"""Money constants and rounding."""

from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal(0)
CENT = Decimal("0.01")


def to_cents(value: Decimal) -> Decimal:
    """Round to exact cents, half up. Also an attrs converter: it guards
    against float dust arriving via JSON (e.g. a frontend float sum of
    20.369999999999997), which would keep a month from netting to zero."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)
