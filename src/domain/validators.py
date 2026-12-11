"""attrs field validators for domain values and the commands that build them.

Each raises ValueError naming the field.
"""

from decimal import Decimal

from attrs import Attribute


def not_blank(
    _instance: object,
    attribute: Attribute[str] | Attribute[bytes],
    value: str | bytes,
) -> None:
    """Reject empty or whitespace-only text or bytes."""
    if not value or value.isspace():
        raise ValueError(f"{attribute.name} must not be empty")


def positive(
    _instance: object,
    attribute: Attribute[int] | Attribute[Decimal],
    value: int | Decimal,
) -> None:
    """Reject a number that is zero or less."""
    if value <= 0:
        raise ValueError(f"{attribute.name} must be positive, got {value}")


def non_negative(
    _instance: object,
    attribute: Attribute[int] | Attribute[Decimal],
    value: int | Decimal,
) -> None:
    """Reject a number below zero."""
    if value < 0:
        raise ValueError(f"{attribute.name} must not be negative, got {value}")
