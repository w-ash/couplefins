"""The home's loans: entered once, closed or replaced, never edited but for
the statement balance."""

from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Final
import uuid

import attrs
from attrs import define, field

from src.application.use_cases._shared.command_validators import (
    as_validation_error,
    bounded_int,
    build_validated,
)
from src.application.use_cases._shared.entity_lookup import require_asset, require_by_id
from src.application.use_cases._shared.household_clock import household_date
from src.application.use_cases._shared.transaction_reads import fetch_labelled_rows
from src.domain.entities.loan import Loan, LoanKind
from src.domain.entities.obligation import Obligation
from src.domain.exceptions import ValidationError
from src.domain.loans import linked_rows, loan_tag
from src.domain.money import to_cents
from src.domain.obligations import generate_loan_payment_obligations
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.tags import slugify

MAX_PAYMENT_MONTHS: Final = 24
_RATE_EXP = Decimal("0.001")


def _quantize_rate(value: Decimal) -> Decimal:
    """attrs converter — an annual rate persists as a percent to 0.001."""
    return value.quantize(_RATE_EXP, rounding=ROUND_HALF_UP)


@define(frozen=True, slots=True)
class LoanTerms:
    """A new loan, as entered: every value of the loan but its identity,
    slug, and history (`Loan` checks them). ``annual_rate`` is a percent
    (6.5 for 6.5%); the statement balance and its date anchor the loan's
    balance."""

    name: str = field(converter=str.strip)
    lender: str = field(converter=str.strip)
    kind: LoanKind
    principal: Decimal = field(converter=to_cents)
    annual_rate: Decimal = field(converter=_quantize_rate)
    payment: Decimal = field(converter=to_cents)
    first_due_on: date
    statement_balance: Decimal = field(converter=to_cents)
    statement_balance_as_of: date
    term_months: int | None = None
    notes: str = ""


@define(frozen=True, slots=True)
class UpdateLoanStatementCommand:
    """The balance on the servicer's statement of ``as_of``."""

    loan_id: uuid.UUID
    balance: Decimal = field(converter=to_cents)
    as_of: date


@define(frozen=True, slots=True)
class AddLoanPaymentObligationsCommand:
    loan_id: uuid.UUID
    months: int = field(validator=bounded_int(1, MAX_PAYMENT_MONTHS))


@define(frozen=True, slots=True)
class ReplaceLoanResult:
    replaced: Loan  # closed, naming its replacement
    replacement: Loan


async def _add_loan(
    uow: UnitOfWorkProtocol, terms: LoanTerms, asset_id: uuid.UUID
) -> Loan:
    """Save a new open loan on the asset, with its slug from its name.

    Raise ValidationError when the loan rejects a term (a name with no
    letter or digit among them) or another loan has the same slug.
    """
    loan = build_validated(
        Loan,
        attrs.asdict(terms, recurse=False),
        id=uuid.uuid4(),
        asset_id=asset_id,
        slug=slugify(terms.name),
        replaced_by_loan_id=None,
        closed_on=None,
        created_at=datetime.now(UTC),
    )
    if await uow.loans.get_by_slug(loan.slug) is not None:
        raise ValidationError(
            f"A loan already uses the tag {loan_tag(loan)}; name this loan differently"
        )
    return await uow.loans.save(loan)


async def _close(
    uow: UnitOfWorkProtocol,
    loan: Loan,
    closed_on: date,
    replaced_by: uuid.UUID | None = None,
) -> Loan:
    """Close an open loan on `closed_on`, any date, replaced by
    `replaced_by` when given, and save it.

    A closed loan has no more payments, so its unpaid payment obligations
    due after `closed_on` are deleted; the others stay with its history.
    Raise ValidationError when the loan is closed already.
    """
    if not loan.is_open:
        raise ValidationError(f"Loan {loan.name!r} is already closed")
    closed = as_validation_error(
        attrs.evolve, loan, closed_on=closed_on, replaced_by_loan_id=replaced_by
    )
    stale = [
        o.id
        for o in await uow.obligations.get_by_loan_id(loan.id)
        if o.kind == "loan_payment" and not o.is_paid and o.due_on > closed_on
    ]
    await uow.obligations.delete_by_ids(stale)
    return await uow.loans.save(closed)


async def list_loans(uow: UnitOfWorkProtocol) -> list[Loan]:
    """Every loan on the couple's home, open and closed, in the order they
    were created. None before the home is set up."""
    asset = await uow.co_owned_assets.get_current()
    return await uow.loans.get_by_asset_id(asset.id) if asset else []


async def create_loan(uow: UnitOfWorkProtocol, terms: LoanTerms) -> Loan:
    """Record a loan on the couple's home. Its payment rows link to it
    by the tag `loan:<slug>`, the slug from its name.

    Raise ValidationError before the home is set up, when the name gives
    no slug or another loan's slug, and when a term is out of range.
    """
    asset = await require_asset(uow)
    loan = await _add_loan(uow, terms, asset.id)
    await uow.commit()
    return loan


async def replace_loan(
    uow: UnitOfWorkProtocol, loan_id: uuid.UUID, closed_on: date, replacement: LoanTerms
) -> ReplaceLoanResult:
    """Replace an open loan with a new one, as at a refinance.

    The old loan closes on `closed_on` and names its replacement; it
    keeps its terms, payments, and paid obligations. Raise NotFoundError
    when the loan does not exist, and ValidationError when it is closed
    already or a value of either loan is rejected.
    """
    loan = await require_by_id(uow.loans.get_by_id, loan_id, "Loan")
    added = await _add_loan(uow, replacement, loan.asset_id)
    replaced = await _close(uow, loan, closed_on, replaced_by=added.id)
    await uow.commit()
    return ReplaceLoanResult(replaced=replaced, replacement=added)


async def close_loan(
    uow: UnitOfWorkProtocol, loan_id: uuid.UUID, closed_on: date
) -> Loan:
    """Close a loan no longer carried, on any date: a bridge loan is often
    paid off before its first due date. It leaves the open loans and
    keeps its history; its unpaid payment obligations due after
    `closed_on` are deleted. Raise NotFoundError when the loan does not
    exist, and ValidationError when it is closed already."""
    loan = await require_by_id(uow.loans.get_by_id, loan_id, "Loan")
    closed = await _close(uow, loan, closed_on)
    await uow.commit()
    return closed


async def update_loan_statement(
    uow: UnitOfWorkProtocol, command: UpdateLoanStatementCommand
) -> Loan:
    """Re-anchor a loan's balance on a new statement: payments on or
    before its date no longer count. The one edit a loan takes in place.
    Raise NotFoundError when the loan does not exist, and
    ValidationError when the balance is negative."""
    loan = await require_by_id(uow.loans.get_by_id, command.loan_id, "Loan")
    anchored = as_validation_error(
        attrs.evolve,
        loan,
        statement_balance=command.balance,
        statement_balance_as_of=command.as_of,
    )
    saved = await uow.loans.save(anchored)
    await uow.commit()
    return saved


async def delete_loan(uow: UnitOfWorkProtocol, loan_id: uuid.UUID) -> None:
    """Delete a loan entered by mistake: a loan's terms cannot be edited,
    so a typo is fixed by deleting and entering it again.

    Raise NotFoundError when the loan does not exist, and ValidationError
    once it has history: a row tagged with it, an obligation, or a loan
    it replaced.
    """
    loan = await require_by_id(uow.loans.get_by_id, loan_id, "Loan")
    tag = loan_tag(loan)
    if linked_rows(loan, await fetch_labelled_rows(uow, tag)):
        raise ValidationError(f"Rows are tagged {tag}; remove the tag from them first")
    if await uow.obligations.get_by_loan_id(loan.id):
        raise ValidationError(f"Loan {loan.name!r} has obligations; delete them first")
    if await uow.loans.exists_replaced_by(loan.id):
        raise ValidationError(
            f"Loan {loan.name!r} replaced another loan and keeps its history"
        )
    await uow.loans.delete(loan.id)
    await uow.commit()


async def add_loan_payment_obligations(
    uow: UnitOfWorkProtocol,
    command: AddLoanPaymentObligationsCommand,
    *,
    today: date | None = None,
) -> list[Obligation]:
    """Add the loan's next monthly payments as obligations, from its
    schedule: from the first day of `today`'s month (the household's today when
    None), only after its latest payment obligation, and in months that
    have none. Fewer are added when its term runs out. Return the ones
    added, in due order.

    Raise NotFoundError when the loan does not exist, and
    ValidationError when it is closed.
    """
    loan = await require_by_id(uow.loans.get_by_id, command.loan_id, "Loan")
    if not loan.is_open:
        raise ValidationError(f"Loan {loan.name!r} is closed")
    existing = await uow.obligations.get_by_loan_id(loan.id)
    added = generate_loan_payment_obligations(
        loan, existing, command.months, today or household_date()
    )
    saved = await uow.obligations.save_batch(added)
    await uow.commit()
    return saved
