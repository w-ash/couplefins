"""Advances: purchases an owner paid for that the joint account should pay for.

An owner advances money when they buy something from a personal account and tag
the row `joint`. A joint row labelled `repays:<name>` repays that owner; the
name is a slug (`slugify`). The
advance is the spending, on its own date; the repayment is none, and lowers
what the joint account owes. The figures are computed from the rows on each
read and never stored.
"""

from collections.abc import Iterable, Mapping, Sequence, Set
from datetime import date, timedelta
from decimal import Decimal
from typing import Final, Literal
from uuid import UUID

from attrs import define, evolve

from src.domain.constants import REPAYS_TAG_PREFIX, SplitDefaults
from src.domain.entities.person import Person
from src.domain.entities.transaction import Transaction, newest_first
from src.domain.filters import (
    depositor_of,
    in_spending_category,
    is_advance_row,
    is_joint_row,
    is_reconciliation_relevant,
    is_repayment_row,
    payer_of,
)
from src.domain.money import ZERO
from src.domain.tags import check_one_in_namespace, namespaced_tags, slugify

# How far apart a bank may post the two sides of one transfer.
_LANDING_WINDOW: Final = timedelta(days=3)

type AdvanceEntryKind = Literal["purchase", "repayment"]


@define(frozen=True, slots=True)
class AdvanceEntry:
    """One row behind an owner's balance. ``amount`` is what it adds to what
    the joint account owes: a purchase adds, a refund or a repayment takes off."""

    id: UUID
    date: date
    kind: AdvanceEntryKind
    account_name: str
    merchant: str
    notes: str
    amount: Decimal


@define(frozen=True, slots=True)
class OwnerAdvances:
    """One owner's advances and repayments, newest first, and their totals."""

    person_id: UUID
    entries: tuple[AdvanceEntry, ...]

    def _total(self, kind: AdvanceEntryKind) -> Decimal:
        return sum((e.amount for e in self.entries if e.kind == kind), ZERO)

    @property
    def advanced(self) -> Decimal:
        """What the owner advanced, less refunds."""
        return self._total("purchase")

    @property
    def repaid(self) -> Decimal:
        return ZERO - self._total("repayment")

    @property
    def owed(self) -> Decimal:
        """What the joint account still owes; negative when it overpaid."""
        return self.advanced - self.repaid


@define(frozen=True, slots=True)
class AdvancesSection:
    """Each owner's advances, in persons order, and the joint payments that
    may repay an owner but don't say which."""

    owners: tuple[OwnerAdvances, ...]
    unattributed: tuple[AdvanceEntry, ...]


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
    slugs = {p.id: slugify(p.name) for p in persons}
    return {f"{REPAYS_TAG_PREFIX}{slug}": id for id, slug in slugs.items() if slug}


def check_repays_labels(tags: Iterable[str], persons: Sequence[Person]) -> None:
    """Raise ValueError when a `repays:` label names neither owner, or when
    two name both: one row repays one owner."""
    tags = tuple(tags)
    check_one_in_namespace(tags, REPAYS_TAG_PREFIX)
    owners = _owner_by_label(persons)
    for tag in tags:
        if tag.startswith(REPAYS_TAG_PREFIX) and tag not in owners:
            raise ValueError(f"{tag!r} names nobody; use {' or '.join(owners)}")


def _entry(tx: Transaction) -> AdvanceEntry:
    """A purchase or a repayment as an entry. Money out of the joint account
    lowers what it owes; an owner's own money out raises it."""
    joint = is_joint_row(tx)
    return AdvanceEntry(
        id=tx.id,
        date=tx.date,
        kind="repayment" if joint else "purchase",
        account_name=tx.account,
        merchant=tx.merchant,
        notes=tx.notes,
        amount=tx.amount if joint else ZERO - tx.amount,
    )


def _repaid_owner(tx: Transaction, owners: Mapping[str, UUID]) -> UUID | None:
    """The owner a repayment names, or None when it names neither or both."""
    named = [owners[t] for t in tx.tags if t in owners]
    return named[0] if len(named) == 1 else None


def owner_advances(
    rows: Iterable[Transaction],
    persons: Sequence[Person],
    non_spending_categories: Set[str],
) -> tuple[OwnerAdvances, ...]:
    """Each owner's advances and repayments, in the order of `persons`.

    Excluded and settlement rows count nowhere, nor does a repayment that
    does not name one owner.
    """
    entries: dict[UUID, list[AdvanceEntry]] = {p.id: [] for p in persons}
    owners = _owner_by_label(persons)
    for tx in newest_first(filter(is_reconciliation_relevant, rows)):
        if is_repayment_row(tx):
            owner = _repaid_owner(tx, owners)
            if owner is not None:
                entries[owner].append(_entry(tx))
        elif is_advance_row(tx) and in_spending_category(tx, non_spending_categories):
            entries[payer_of(tx)].append(_entry(tx))
    return tuple(OwnerAdvances(p.id, tuple(entries[p.id])) for p in persons)


def _take_landing(tx: Transaction, landings: list[Transaction]) -> bool:
    """Find the row where a transfer out landed in another joint account, the
    nearest in time, and take it from `landings`. False when there is none."""
    twins = [
        row
        for row in landings
        if row.amount == -tx.amount
        and row.account_id != tx.account_id
        and abs(row.date - tx.date) <= _LANDING_WINDOW
    ]
    if not twins:
        return False
    landings.remove(min(twins, key=lambda row: abs(row.date - tx.date)))
    return True


def unattributed_payouts(
    joint_rows: Iterable[Transaction],
    persons: Sequence[Person],
    non_spending_categories: Set[str],
) -> tuple[AdvanceEntry, ...]:
    """Joint payments that may repay an owner but don't say which, newest
    first: a repayment that does not name one owner, and a transfer out with no
    label that did not land in another joint account. Any other label (`pot:`,
    `loan:`) says what a transfer is for."""
    owners = _owner_by_label(persons)
    rows = newest_first(filter(is_reconciliation_relevant, joint_rows))
    transfers = [
        tx
        for tx in rows
        if not is_repayment_row(tx)
        and not in_spending_category(tx, non_spending_categories)
    ]
    landings = [tx for tx in transfers if tx.amount > 0 and depositor_of(tx) is None]
    # A labelled move takes its own landing first, so it can't hide a payment.
    outgoing = sorted(
        (tx for tx in transfers if tx.amount < 0),
        key=lambda tx: not namespaced_tags(tx.tags),
    )
    unexplained = {
        tx.id
        for tx in outgoing
        if not _take_landing(tx, landings) and not namespaced_tags(tx.tags)
    } | {
        tx.id
        for tx in rows
        if is_repayment_row(tx) and _repaid_owner(tx, owners) is None
    }
    return tuple(_entry(tx) for tx in rows if tx.id in unexplained)
