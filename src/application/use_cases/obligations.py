"""The home's obligations: payments that come due, entered and edited
freely, each linked to the row that paid it."""

from datetime import date
from decimal import Decimal
import uuid

import attrs
from attrs import define, field

from src.application.use_cases._shared.command_validators import (
    as_validation_error,
    build_validated,
)
from src.application.use_cases._shared.entity_lookup import require_asset, require_by_id
from src.application.use_cases._shared.transaction_reads import fetch_listed_rows
from src.domain.entities.obligation import Obligation, ObligationKind
from src.domain.exceptions import NotFoundError, ValidationError
from src.domain.money import to_cents
from src.domain.obligations import (
    PaymentCandidate,
    candidate_window,
    find_payment_candidates,
    paid_by_others,
)
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


def _blank_as_none(value: str | None) -> str | None:
    """attrs converter — text without its outer spaces; None when blank."""
    stripped = (value or "").strip()
    return stripped or None


@define(frozen=True, slots=True)
class ObligationTerms:
    """An obligation, as entered: every value but its identity and the row
    that paid it (`Obligation` checks them). ``pays_from`` is a pot's or an
    account's name, None when blank."""

    kind: ObligationKind
    description: str = field(converter=str.strip)
    amount: Decimal = field(converter=to_cents)
    due_on: date
    is_estimate: bool = False
    late_after: date | None = None
    pays_from: str | None = field(default=None, converter=_blank_as_none)
    loan_id: uuid.UUID | None = None
    notes: str = ""


async def _build(
    uow: UnitOfWorkProtocol,
    current: Obligation | None,
    asset_id: uuid.UUID,
    terms: ObligationTerms,
) -> Obligation:
    """The obligation the terms describe: `current` with every value but
    the row that paid it replaced, or a new unpaid obligation of the asset
    when `current` is None.

    Raise NotFoundError when its loan does not exist, and ValidationError
    when its loan is another asset's or the obligation rejects a value.
    """
    if terms.loan_id is not None:
        loan = await require_by_id(uow.loans.get_by_id, terms.loan_id, "Loan")
        if loan.asset_id != asset_id:
            raise ValidationError(f"Loan {loan.id} is not this home's")
    values = attrs.asdict(terms, recurse=False)
    if current is None:
        return build_validated(
            Obligation,
            values,
            id=uuid.uuid4(),
            asset_id=asset_id,
            paid_by_transaction_id=None,
        )
    return as_validation_error(attrs.evolve, current, **values)


async def list_obligations(uow: UnitOfWorkProtocol) -> list[Obligation]:
    """Every obligation of the couple's home, paid or not, in due order.
    None before the home is set up."""
    asset = await uow.co_owned_assets.get_current()
    return await uow.obligations.get_by_asset_id(asset.id) if asset else []


async def create_obligation(
    uow: UnitOfWorkProtocol, terms: ObligationTerms
) -> Obligation:
    """Record a payment that comes due on the couple's home, unpaid.

    Raise ValidationError before the home is set up or when a value is
    rejected, and NotFoundError when its loan does not exist.
    """
    asset = await require_asset(uow)
    saved = await uow.obligations.save(await _build(uow, None, asset.id, terms))
    await uow.commit()
    return saved


async def update_obligation(
    uow: UnitOfWorkProtocol, obligation_id: uuid.UUID, terms: ObligationTerms
) -> Obligation:
    """Replace every value of an obligation but the row that paid it, as
    when the bill replaces an estimate.

    Raise NotFoundError when the obligation or its loan does not exist,
    and ValidationError when a value is rejected.
    """
    current = await require_by_id(
        uow.obligations.get_by_id, obligation_id, "Obligation"
    )
    saved = await uow.obligations.save(
        await _build(uow, current, current.asset_id, terms)
    )
    await uow.commit()
    return saved


async def delete_obligation(uow: UnitOfWorkProtocol, obligation_id: uuid.UUID) -> None:
    """Delete an obligation. The row that paid it stays. Raise
    NotFoundError when it does not exist."""
    if not await uow.obligations.delete(obligation_id):
        raise NotFoundError(f"Obligation {obligation_id} not found")
    await uow.commit()


async def mark_obligation_paid(
    uow: UnitOfWorkProtocol, obligation_id: uuid.UUID, transaction_id: uuid.UUID | None
) -> Obligation:
    """Link an obligation to the row that paid it, or unlink it when
    `transaction_id` is None.

    The row itself does not change, so no settlement, budget, or
    finalized month moves. Raise NotFoundError when the obligation or
    the row does not exist, and ValidationError when the row is not
    money out or already pays another obligation.
    """
    obligation = await require_by_id(
        uow.obligations.get_by_id, obligation_id, "Obligation"
    )
    if transaction_id is not None:
        row = await require_by_id(
            uow.transactions.get_by_id, transaction_id, "Transaction"
        )
        if row.amount >= 0:
            raise ValidationError("A payment is money out; this row is money in")
        others = await uow.obligations.get_by_asset_id(obligation.asset_id)
        if row.id in paid_by_others(obligation, others):
            raise ValidationError(
                "This row already pays another obligation; unlink it there first"
            )
    saved = await uow.obligations.save(
        attrs.evolve(obligation, paid_by_transaction_id=transaction_id)
    )
    await uow.commit()
    return saved


async def find_obligation_payment_candidates(
    uow: UnitOfWorkProtocol, obligation_id: uuid.UUID
) -> list[PaymentCandidate]:
    """The rows near the obligation's due date and amount that may pay
    it, best first, from every account, transfers included, less the rows
    that pay another obligation. A row tagged with the obligation's loan
    ranks higher. Raise NotFoundError when the obligation does not exist."""
    obligation = await require_by_id(
        uow.obligations.get_by_id, obligation_id, "Obligation"
    )
    others = await uow.obligations.get_by_asset_id(obligation.asset_id)
    loan = (
        await uow.loans.get_by_id(obligation.loan_id)
        if obligation.loan_id is not None
        else None
    )
    rows = await fetch_listed_rows(uow, candidate_window(obligation))
    return find_payment_candidates(obligation, rows, obligations=others, loan=loan)
