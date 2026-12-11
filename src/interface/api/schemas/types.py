"""Shared Pydantic type aliases for API schemas."""

from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, WithJsonSchema


class Response(BaseModel):
    """Base of response models: validates from objects by attribute."""

    model_config = ConfigDict(from_attributes=True)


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


def _two_places(value: Decimal) -> str:
    return f"{value:.2f}"


# Money for the ext API (`/api/ext/v1`): a decimal string with two places,
# such as "-80.00", so no reader parses a float.
DecimalString = Annotated[
    Decimal,
    PlainSerializer(_two_places, return_type=str, when_used="json"),
    WithJsonSchema({"type": "string", "format": "decimal", "examples": ["-80.00"]}),
]
