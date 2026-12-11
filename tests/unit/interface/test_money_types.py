from decimal import Decimal

from pydantic import BaseModel
from pydantic_core import PydanticSerializationError
import pytest

from src.interface.api.schemas.types import DecimalString


class _Figure(BaseModel):
    value: DecimalString


def test_a_figure_serializes_with_two_places() -> None:
    assert _Figure(value=Decimal(500)).model_dump_json() == '{"value":"500.00"}'


@pytest.mark.parametrize("stored", ["1E+1000000", "NaN", "1000000000000"])
def test_a_stored_figure_out_of_range_is_refused_not_spelled_out(stored: str) -> None:
    figure = _Figure.model_construct(value=Decimal(stored))
    with pytest.raises(PydanticSerializationError, match="out of range"):
        figure.model_dump_json()
