from collections.abc import Iterable

from src.domain.entities.transaction import Transaction
from src.domain.exceptions import ValidationError
from src.domain.filters import is_joint_row

# Why an edit or a link refuses a joint row, as `reject_joint_rows` reasons.
NO_PAYER_SPLIT = "A joint-account row has no payer split — set its owner shares"
NOT_A_SETTLEMENT_LEG = "A joint-account row cannot be a settlement leg"


def reject_joint_rows(transactions: Iterable[Transaction], reason: str) -> None:
    """Raise ValidationError(reason) if any row is a joint account's."""
    if any(is_joint_row(tx) for tx in transactions):
        raise ValidationError(reason)
