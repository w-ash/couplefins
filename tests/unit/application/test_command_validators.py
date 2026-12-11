import pytest

from src.application.use_cases._shared.command_validators import as_validation_error
from src.domain.exceptions import ValidationError
from src.domain.split_rules import check_payer_percentage


def test_as_validation_error_passes_a_valid_value() -> None:
    as_validation_error(check_payer_percentage, 0)
    as_validation_error(check_payer_percentage, 50)
    as_validation_error(check_payer_percentage, 100)


@pytest.mark.parametrize("pct", [150, -1])
def test_as_validation_error_raises_the_checks_value_error(pct: int) -> None:
    with pytest.raises(ValidationError, match="payer_percentage"):
        as_validation_error(check_payer_percentage, pct)
