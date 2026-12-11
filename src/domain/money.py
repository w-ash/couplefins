"""Money constants, rounding, and the bounds of a money amount."""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

ZERO = Decimal(0)
CENT = Decimal("0.01")
# Whole-number digits a money amount may have: under a trillion either way,
# past any figure the household holds.
MONEY_DIGITS = 12


def in_money_range(value: Decimal) -> bool:
    """True when ``value`` is finite and under a trillion either way.

    Reads the exponent only, so a huge value costs nothing to check.
    """
    return value.is_finite() and value.adjusted() < MONEY_DIGITS


def _check_range(value: Decimal) -> Decimal:
    if not value.is_finite():
        raise ValueError("non-finite amount")
    if not in_money_range(value):
        raise ValueError("amount of a trillion or more")
    return value


def cents_of(value: Decimal) -> Decimal:
    """``value`` rounded to the cent, for an amount that may carry float dust.

    Raise ValueError when it is not finite or is a trillion or more either way.
    """
    return to_cents(_check_range(value))


def check_money(value: Decimal) -> Decimal:
    """Return ``value`` when it is a money amount.

    Raise ValueError when it is not finite, is a trillion or more either way,
    or has more than two decimal places.
    """
    if _check_range(value) != value.quantize(CENT):
        raise ValueError("amount with more than two decimal places")
    return value


def parse_money(raw: object) -> Decimal:
    """The money amount that ``raw`` (a number or its text) names.

    Raise ValueError when it names none.
    """
    try:
        value = Decimal(str(raw))
    except InvalidOperation as e:
        raise ValueError("invalid amount") from e
    return check_money(value)


def to_cents(value: Decimal) -> Decimal:
    """Round to exact cents, half up. Also an attrs converter: it guards
    against float dust arriving via JSON (e.g. a frontend float sum of
    20.369999999999997), which would keep a month from netting to zero."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)
