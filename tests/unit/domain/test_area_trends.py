from decimal import Decimal

import pytest

from src.domain.area_trends import band


@pytest.mark.parametrize(
    ("forecast", "expected"),
    [("9000", "within"), ("10000", "within"), ("10500", "watch"), ("10700", "over"),
     ("11000", "over"), ("11001", "well_over")],
)  # fmt: skip
def test_bands_at_5_and_10_percent(forecast: str, expected: str) -> None:
    assert band(Decimal(10000), Decimal(forecast)) == expected


def test_unknown_without_figures() -> None:
    assert band(None, Decimal(1)) == "unknown"
    assert band(Decimal(0), Decimal(1)) == "unknown"
