from uuid import UUID

from attrs import define, field

from src.domain.validators import not_blank

_MIN_PATTERN_LENGTH = 2


@define(frozen=True, slots=True)
class SettlementMerchant:
    id: UUID
    name: str = field(validator=not_blank)
    merchant_pattern: str

    def __attrs_post_init__(self) -> None:
        if len(self.merchant_pattern) < _MIN_PATTERN_LENGTH:
            raise ValueError(
                f"merchant_pattern must be at least {_MIN_PATTERN_LENGTH} characters"
            )
