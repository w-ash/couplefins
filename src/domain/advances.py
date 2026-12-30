"""Advances: purchases an owner paid for that the joint account should pay for.

An owner advances money when they buy something from a personal account and tag
the row `joint`. A joint row labelled `repays:<name>` repays that owner; the
name is a slug (`slugify`). The
advance is the spending, on its own date; the repayment is none, and lowers
what the joint account owes. The figures are computed from the rows on each
read and never stored.
"""

from collections.abc import Iterable, Sequence, Set
from decimal import Decimal
from uuid import UUID

from attrs import define, evolve

from src.domain.constants import REPAYS_TAG_PREFIX, SplitDefaults
from src.domain.entities.person import Person
from src.domain.entities.transaction import Transaction
from src.domain.filters import (
    in_spending_category,
    is_advance_row,
    is_reconciliation_relevant,
    is_repayment_row,
    payer_of,
)
from src.domain.money import ZERO
from src.domain.tags import check_one_in_namespace, slugify


@define(frozen=True, slots=True)
class OwnerAdvances:
    """What one owner advanced, less refunds, and what was repaid."""

    person_id: UUID
    advanced: Decimal
    repaid: Decimal

    @property
    def owed(self) -> Decimal:
        """What the joint account still owes; negative when it overpaid."""
        return self.advanced - self.repaid


def with_advance_split(tx: Transaction) -> Transaction:
    """An advance as household spending with no payer split; any other row
    unchanged. Every write that can make a row an advance passes through
    this, so the stored split never disagrees with the tag."""
    if not is_advance_row(tx):
        return tx
    return evolve(
        tx, household=True, payer_percentage=SplitDefaults.MAX_PAYER_PERCENTAGE
    )


def is_uncounted_advance(tx: Transaction, non_spending_categories: Set[str]) -> bool:
    """True when an advance's category is no spending, such as a purchase
    filed as a card payment: it is then neither spending nor owed."""
    return is_advance_row(tx) and not in_spending_category(tx, non_spending_categories)


def _owner_by_label(persons: Iterable[Person]) -> dict[str, UUID]:
    return {f"{REPAYS_TAG_PREFIX}{slugify(p.name)}": p.id for p in persons}


def check_repays_labels(tags: Iterable[str], persons: Sequence[Person]) -> None:
    """Raise ValueError when a `repays:` label names neither owner, or when
    two name both: one row repays one owner."""
    tags = tuple(tags)
    check_one_in_namespace(tags, REPAYS_TAG_PREFIX)
    owners = _owner_by_label(persons)
    for tag in tags:
        if tag.startswith(REPAYS_TAG_PREFIX) and tag not in owners:
            raise ValueError(f"{tag!r} names nobody; use {' or '.join(owners)}")


def compute_advances(
    rows: Iterable[Transaction],
    persons: Sequence[Person],
    non_spending_categories: Set[str],
) -> tuple[OwnerAdvances, ...]:
    """Each owner's advances and repayments, in the order of `persons`.

    Excluded and settlement rows count nowhere, nor does a repayment whose
    label names neither owner.
    """
    advanced = {p.id: ZERO for p in persons}
    repaid = dict(advanced)
    owners = _owner_by_label(persons)
    for tx in filter(is_reconciliation_relevant, rows):
        if is_repayment_row(tx):
            owner = next((owners[t] for t in tx.tags if t in owners), None)
            if owner is not None:
                repaid[owner] -= tx.amount
        elif is_advance_row(tx) and in_spending_category(tx, non_spending_categories):
            advanced[payer_of(tx)] -= tx.amount
    return tuple(OwnerAdvances(p.id, advanced[p.id], repaid[p.id]) for p in persons)
