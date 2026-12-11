from decimal import Decimal

import pytest

from src.domain.money import to_cents


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Decimal("20.369999999999997"), Decimal("20.37")),
        (Decimal("0.005"), Decimal("0.01")),
        (Decimal("-0.005"), Decimal("-0.01")),
        (Decimal(3), Decimal("3.00")),
    ],
)
def test_to_cents_rounds_half_up(value: Decimal, expected: Decimal) -> None:
    assert to_cents(value) == expected
