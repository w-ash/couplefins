"""A row as a joint account's, and back: the transforms behind importing a
row on a joint label and marking or unmarking a label joint, and the refusal
of a joint row where a payer is needed."""

from collections.abc import Iterable, Sequence
from uuid import UUID

from attrs import evolve

from src.domain.advances import with_advance_split
from src.domain.constants import SplitDefaults
from src.domain.entities.account import personal_account_id
from src.domain.entities.person import Person
from src.domain.entities.transaction import Transaction
from src.domain.exceptions import ValidationError
from src.domain.filters import is_advance_row, is_joint_row
from src.domain.parsing.depositor import match_depositor
from src.domain.splits import owner_shares

# Why an edit or a link refuses a joint row, as `reject_joint_rows` reasons.
_NO_PAYER_SPLIT = "A joint-account row has no payer split — set its owner shares"
_ADVANCE_SPLIT = (
    "The joint account pays for a row tagged joint, so it has no payer split — "
    "remove the tag to split it"
)
NOT_A_SETTLEMENT_LEG = "A joint-account row cannot be a settlement leg"


def reject_joint_rows(transactions: Iterable[Transaction], reason: str) -> None:
    """Raise ValidationError(reason) if any row is a joint account's."""
    if any(is_joint_row(tx) for tx in transactions):
        raise ValidationError(reason)


def reject_rows_without_payer_split(transactions: Iterable[Transaction]) -> None:
    """Raise ValidationError if any row takes no payer split: a joint
    account's row, or one that the joint account should pay for."""
    rows = list(transactions)
    reject_joint_rows(rows, _NO_PAYER_SPLIT)
    if any(map(is_advance_row, rows)):
        raise ValidationError(_ADVANCE_SPLIT)


def as_joint_row(
    tx: Transaction,
    *,
    account_id: UUID,
    persons: Sequence[Person],
    carry_split: bool,
) -> Transaction:
    """Return a personal row as the joint account's row.

    The row has no payer, is household, is unsplit, and is out of settlement.
    With `carry_split`, a hand-set split (payer_percentage < 100) becomes the
    owner shares: the old payer keeps their percentage, the partner takes
    the rest. Money in (amount > 0) names its depositor when exactly one of
    `persons` appears in its merchant, statement, or notes.
    """
    split = carry_split and tx.payer_percentage < SplitDefaults.MAX_PAYER_PERCENTAGE
    return evolve(
        tx,
        account_id=account_id,
        payer_person_id=None,
        payer_percentage=SplitDefaults.MAX_PAYER_PERCENTAGE,
        household=True,
        is_settlement=False,
        owner_shares=owner_shares(tx, [p.id for p in persons]) if split else None,
        depositor_person_id=(
            match_depositor((tx.merchant, tx.original_statement, tx.notes), persons)
            if tx.amount > 0
            else None
        ),
    )


def as_personal_row(tx: Transaction, uploader: UUID) -> Transaction:
    """Return a joint row as its uploader's personal row: paid by them,
    household, and unsplit unless its owner shares carry a split back to the
    uploader's percentage. An advance is unsplit."""
    return with_advance_split(
        evolve(
            tx,
            account_id=personal_account_id(uploader, tx.account),
            payer_person_id=uploader,
            payer_percentage=(
                tx.owner_shares[uploader]
                if tx.owner_shares is not None
                else SplitDefaults.MAX_PAYER_PERCENTAGE
            ),
            household=True,
            owner_shares=None,
            depositor_person_id=None,
        )
    )
