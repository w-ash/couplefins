"""The home's obligations, as the House use cases enter them.

An obligation's terms (`ObligationTerms`) are entered and edited freely. It
belongs to the couple's asset, which must exist first. The terms only
normalize what was entered; the entity checks the values.
"""

from datetime import date
from decimal import Decimal
import uuid

import attrs
from attrs import define, field

from src.application.use_cases._shared.command_validators import (
    as_validation_error,
    build_validated,
)
from src.application.use_cases._shared.entity_lookup import require_by_id
from src.domain.entities.obligation import Obligation, ObligationKind
from src.domain.exceptions import ValidationError
from src.domain.money import to_cents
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


async def build_obligation(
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
