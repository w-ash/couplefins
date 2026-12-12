"""Shared Pydantic type aliases for API schemas."""

from decimal import Decimal
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    WithJsonSchema,
)

from src.domain.constants import SplitDefaults
from src.domain.money import MONEY_DIGITS, cents_of, check_money, in_money_range


class Response(BaseModel):
    """Base of response models: validates from objects by attribute."""

    model_config = ConfigDict(from_attributes=True)


# Caps on what a caller types, so an unauthenticated request cannot send a huge
# name (kept as a rate-limit key and logged) or a huge password (hashed).
NameField = Annotated[str, Field(max_length=50)]
PasswordField = Annotated[str, Field(max_length=1024)]

Year = Annotated[int, Field(ge=1, le=9999)]
Month = Annotated[int, Field(ge=1, le=12)]

# Decimal precision on input (JSON number → Decimal via str intermediary),
# serialized as a JSON number on output (lossless for 2-decimal monetary values),
# and generates `type: number` in the OpenAPI schema so TypeScript gets `number`.
MoneyField = Annotated[
    Decimal,
    PlainSerializer(float, return_type=float, when_used="json"),
    WithJsonSchema({"type": "number"}),
]

# A percent (0-100), serialized exactly as MoneyField is.
PercentField = MoneyField

_LIMIT = 10**MONEY_DIGITS
_FULL = SplitDefaults.MAX_PAYER_PERCENTAGE

# A money amount sent by the browser: a JSON number, finite and under a trillion
# either way, rounded to the cent, since a browser sum can carry float dust
# (`cents_of`).
MoneyInput = Annotated[
    Decimal,
    AfterValidator(cents_of),
    WithJsonSchema({
        "type": "number",
        "exclusiveMinimum": -_LIMIT,
        "exclusiveMaximum": _LIMIT,
    }),
]


def _check_positive(value: Decimal) -> Decimal:
    if value <= 0:
        raise ValueError("an amount is more than zero")
    return value


# A money amount of at least one cent. The check runs on the rounded value, the
# one that is stored.
PositiveMoneyInput = Annotated[
    MoneyInput,
    AfterValidator(_check_positive),
    WithJsonSchema({
        "type": "number",
        "exclusiveMinimum": 0,
        "exclusiveMaximum": _LIMIT,
    }),
]


def _check_percent(value: Decimal) -> Decimal:
    if not value.is_finite() or not 0 <= value <= _FULL:
        raise ValueError(f"a percent is from 0 to {_FULL}")
    return value


# A percent sent by the browser: a JSON number from 0 to 100.
PercentInput = Annotated[
    Decimal,
    AfterValidator(_check_percent),
    WithJsonSchema({"type": "number", "minimum": 0, "maximum": _FULL}),
]


def _two_places(value: Decimal) -> str:
    """The figure with two places. Refuse a figure out of range, so no stored
    value builds a huge string."""
    if not in_money_range(value):
        raise ValueError("A money figure is out of range")
    return f"{value:.2f}"


# Money for the ext API (`/api/ext/v1`): a decimal string with two places,
# such as "-80.00", so no reader parses a float.
DecimalString = Annotated[
    Decimal,
    PlainSerializer(_two_places, return_type=str, when_used="json"),
    WithJsonSchema({"type": "string", "format": "decimal", "examples": ["-80.00"]}),
]

# Money sent to the ext API: a decimal string under a trillion either way, with
# at most two decimal places (`check_money`).
DecimalStringInput = Annotated[
    Decimal,
    AfterValidator(check_money),
    WithJsonSchema({
        "type": "string",
        "format": "decimal",
        "pattern": rf"^-?\d{{1,{MONEY_DIGITS}}}(\.\d{{1,2}})?$",
        "examples": ["2500.50"],
    }),
]
