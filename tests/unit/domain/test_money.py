from decimal import Decimal

import pytest

from src.domain.money import cents_of, in_money_range, parse_money, to_cents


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


@pytest.mark.parametrize(
    ("raw", "reason"),
    [
        ("1E+1000000", "trillion"),
        ("-1E+1000000", "trillion"),
        ("1000000000000", "trillion"),
        ("Infinity", "non-finite"),
        ("NaN", "non-finite"),
        ("12.345", "two decimal places"),
        ("1E-1000000", "two decimal places"),
        ("twelve", "invalid amount"),
    ],
)
def test_parse_money_refuses_what_is_not_money(raw: str, reason: str) -> None:
    with pytest.raises(ValueError, match=reason):
        parse_money(raw)


@pytest.mark.parametrize("raw", ["0", "-0.10", "500", 147.5, "999999999999.99"])
def test_parse_money_keeps_an_amount(raw: object) -> None:
    assert parse_money(raw) == Decimal(str(raw))


def test_range_check_reads_only_the_exponent() -> None:
    assert not in_money_range(Decimal("1E+1000000"))
    assert in_money_range(Decimal("-999999999999.99"))


def test_cents_of_rounds_dust_and_refuses_what_is_out_of_range() -> None:
    assert cents_of(Decimal("49.999999999999996")) == Decimal("50.00")
    for raw in ("1E+1000000", "NaN", "-1000000000000"):
        with pytest.raises(ValueError, match=r"non-finite|trillion"):
            cents_of(Decimal(raw))
