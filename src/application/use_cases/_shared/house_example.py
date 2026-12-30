"""Illustrative figures for Alice and Bob only. Nothing here is a real household's (CLAUDE.md: public repo).

The House page serves this payload until the real figures replace it, one
section at a time. Totals, percents, differences, and shortfalls come from the
domain functions that the real figures use, so the payload stays consistent
when one hand-written figure changes.
"""

import datetime
from decimal import Decimal
from uuid import UUID

from src.domain.advances import (
    AdvanceEntry,
    AdvanceEntryKind,
    AdvancesSection,
    OwnerAdvances,
)
from src.domain.house import (
    ActivityKind,
    ActivityRow,
    HouseFigures,
    HousePerson,
    LoanFigures,
    ObligationFigures,
    OwnerAmount,
    ShareHistoryPoint,
    bucket,
    owner_deposits,
    put_in_section,
    set_aside_section,
    share_percentages,
    shares_section,
    with_shortfalls,
)
from src.domain.money import ZERO
from src.domain.pots import OwnerFunds

ALICE = UUID(int=1)
BOB = UUID(int=2)

_CHECKING = "Joint checking"


def _on(month: int, day: int, year: int = 2026) -> datetime.date:
    return datetime.date(year, month, day)


_LOAN_BUCKET = bucket(
    "Loan payments", Decimal("2460.00"), Decimal("2460.00"), _on(9, 30)
)
_TAX_BUCKET = bucket("Property tax", Decimal("3620.00"), Decimal("3620.00"), _on(9, 30))
_BUCKETS = (
    _LOAN_BUCKET,
    _TAX_BUCKET,
    bucket("Renovation", Decimal("18500.00"), Decimal("18350.00"), _on(9, 28)),
    bucket("Repairs reserve", Decimal("2400.00")),
)
_TAX_BILL = Decimal("4860.00")


def _loan_payment(
    n: int,
    loan: LoanFigures,
    due: datetime.date,
    late_after: datetime.date,
    paid_by: UUID | None = None,
) -> ObligationFigures:
    """A payment of the loan from the loan bucket, due on `due`; paid by the
    activity row `paid_by` when given, else due."""
    return ObligationFigures(
        id=UUID(int=n),
        name=f"{loan.name} payment",
        kind="loan_payment",
        status="due" if paid_by is None else "paid",
        amount=loan.payment,
        is_estimate=False,
        due=due,
        late_after=late_after,
        pays_from=_LOAN_BUCKET.name,
        loan_id=loan.id,
        paid_by_transaction_id=paid_by,
        shortfall=None,
    )


def _row(
    n: int,
    day: datetime.date,
    kind: ActivityKind,
    budget_line: str | None,
    amount: str,
    shares: tuple[OwnerAmount, ...],
) -> ActivityRow:
    return ActivityRow(
        id=UUID(int=n),
        date=day,
        account_name=_CHECKING,
        person_id=None,
        kind=kind,
        budget_line=budget_line,
        amount=Decimal(amount),
        shares=shares,
    )


def _advance(
    n: int, day: datetime.date, kind: AdvanceEntryKind, merchant: str, amount: str
) -> AdvanceEntry:
    return AdvanceEntry(
        id=UUID(int=n),
        date=day,
        kind=kind,
        account_name=_CHECKING if kind == "repayment" else "Personal card",
        merchant=merchant,
        notes="",
        amount=Decimal(amount),
    )


def example_house(alice: UUID, bob: UUID) -> HouseFigures:
    """The example payload, owned by the persons ``alice`` and ``bob``, in
    that order, so example sections key on the same persons as real ones."""
    owners = (alice, bob)

    def pair(alice_amount: str, bob_amount: str) -> tuple[OwnerAmount, ...]:
        return (
            OwnerAmount(alice, Decimal(alice_amount)),
            OwnerAmount(bob, Decimal(bob_amount)),
        )

    def point(year: int, month: int, alice_cap: str, bob_cap: str) -> ShareHistoryPoint:
        capitals = {alice: Decimal(alice_cap), bob: Decimal(bob_cap)}
        return ShareHistoryPoint(year, month, share_percentages(capitals))

    def deposit(
        n: int, day: datetime.date, person_id: UUID, amount: str
    ) -> ActivityRow:
        """A deposit credits its depositor alone."""
        return ActivityRow(
            id=UUID(int=n),
            date=day,
            account_name=_CHECKING,
            person_id=person_id,
            kind="deposit",
            budget_line=None,
            amount=Decimal(amount),
            shares=tuple(
                OwnerAmount(o, Decimal(amount) if o == person_id else ZERO)
                for o in owners
            ),
        )

    mortgage = LoanFigures(
        id=UUID(int=11),
        name="Mortgage",
        lender="Example Bank",
        kind="amortizing",
        principal=Decimal("300000.00"),
        balance=Decimal("296620.00"),
        rate_percent=Decimal("6.0"),
        payment=Decimal("1798.65"),
        # The 10-01 payment takes 1,484.67 interest and 313.98 principal.
        statement_balance=Decimal("296933.98"),
        statement_balance_as_of=_on(9, 15),
        next_due=_on(11, 1),
        owner_parts=pair("1050.41", "748.24"),
        closed_on=None,
        replaced_by_loan_id=None,
    )
    short_term_loan = LoanFigures(
        id=UUID(int=12),
        name="Short-term loan",
        lender="Example Credit Union",
        kind="interest_only",
        principal=Decimal("40000.00"),
        balance=Decimal("40000.00"),
        rate_percent=Decimal("8.5"),
        payment=Decimal("283.33"),
        statement_balance=Decimal("40000.00"),
        statement_balance_as_of=_on(9, 30),
        next_due=_on(10, 15),
        owner_parts=pair("141.67", "141.66"),
        closed_on=None,
        replaced_by_loan_id=None,
    )
    bridge_loan = LoanFigures(
        id=UUID(int=13),
        name="Bridge loan",
        lender="Example Bank",
        kind="interest_only",
        principal=Decimal("300000.00"),
        balance=ZERO,
        rate_percent=Decimal("9.0"),
        payment=Decimal("2250.00"),
        statement_balance=Decimal("300000.00"),
        statement_balance_as_of=_on(9, 1, 2025),
        next_due=None,
        owner_parts=pair("1125.00", "1125.00"),
        closed_on=_on(3, 31),
        replaced_by_loan_id=mortgage.id,
    )
    return HouseFigures(
        as_of=_on(10, 1),
        persons=(HousePerson(alice, "Alice"), HousePerson(bob, "Bob")),
        put_in=put_in_section(
            owners,
            kinds={
                "closing": pair("36000.00", "24000.00"),
                "loan-interest": pair("11400.00", "8120.00"),
                "loan-principal": pair("1970.00", "1410.00"),
                "property-tax": pair("2840.00", "2020.00"),
                "insurance": pair("1120.00", "800.00"),
                "repair": pair("1940.00", "1380.00"),
                "agreed-work": pair("3130.00", "3870.00"),
            },
            unspent_deposits=pair("15760.00", "11220.00"),
        ),
        shares=shares_section((
            point(2025, 10, "37120.00", "24800.00"),
            point(2025, 11, "38330.00", "25690.00"),
            point(2025, 12, "39540.00", "26580.00"),
            point(2026, 1, "40750.00", "27470.00"),
            point(2026, 2, "41960.00", "28360.00"),
            point(2026, 3, "43170.00", "29250.00"),
            point(2026, 4, "47220.00", "32160.00"),
            point(2026, 5, "48430.00", "33050.00"),
            point(2026, 6, "50600.00", "34980.00"),
            point(2026, 7, "53980.00", "38820.00"),
            point(2026, 8, "57190.00", "40710.00"),
            point(2026, 9, "58400.00", "41600.00"),
        )),
        loans=(mortgage, short_term_loan),
        past_loans=(bridge_loan,),
        upcoming=with_shortfalls(
            (
                _loan_payment(21, short_term_loan, _on(10, 15), _on(10, 25)),
                _loan_payment(22, mortgage, _on(11, 1), _on(11, 16)),
                ObligationFigures(
                    id=UUID(int=23),
                    name="Property tax, first installment",
                    kind="property_tax",
                    status="due",
                    amount=_TAX_BILL,
                    is_estimate=True,
                    due=_on(11, 1),
                    late_after=_on(12, 10),
                    pays_from=_TAX_BUCKET.name,
                    loan_id=None,
                    paid_by_transaction_id=None,
                    shortfall=None,
                ),
            ),
            {b.name: b.balance for b in _BUCKETS},
        ),
        recent_paid=(
            _loan_payment(24, mortgage, _on(10, 1), _on(10, 16), UUID(int=31)),
            _loan_payment(25, short_term_loan, _on(9, 15), _on(9, 25), UUID(int=36)),
            _loan_payment(26, mortgage, _on(9, 1), _on(9, 16), UUID(int=39)),
        ),
        set_aside=set_aside_section(
            _BUCKETS,
            owners=(
                owner_deposits(
                    OwnerFunds(alice, Decimal("24000.00"), ZERO, Decimal("8240.00"))
                ),
                owner_deposits(
                    OwnerFunds(
                        bob,
                        Decimal("14500.00"),
                        Decimal("3000.00"),
                        Decimal("6280.00"),
                    )
                ),
            ),
            bank_balance=Decimal("26830.00"),
            bank_balance_as_of=_on(9, 30),
        ),
        advances=AdvancesSection(
            owners=(
                OwnerAdvances(
                    alice,
                    (
                        _advance(
                            53, _on(9, 27), "repayment", "Card payment", "-600.00"
                        ),
                        _advance(
                            52, _on(9, 20), "purchase", "Appliance store", "900.00"
                        ),
                        _advance(51, _on(9, 18), "purchase", "Paint store", "-40.00"),
                    ),
                ),
                OwnerAdvances(
                    bob,
                    (_advance(54, _on(9, 14), "purchase", "Hardware store", "145.00"),),
                ),
            ),
            unattributed=(),
        ),
        recent_activity=(
            _row(
                31, _on(10, 1), "payment", "mortgage", "-1798.65", mortgage.owner_parts
            ),
            _row(
                32,
                _on(9, 30),
                "transfer",
                "property-tax",
                "-600.00",
                pair("350.40", "249.60"),
            ),
            _row(33, _on(9, 28), "refund", "repair", "185.40", pair("108.27", "77.13")),
            deposit(34, _on(9, 25), alice, "1600.00"),
            deposit(35, _on(9, 25), bob, "1150.00"),
            _row(
                36,
                _on(9, 15),
                "payment",
                "short-term-loan",
                "-283.33",
                short_term_loan.owner_parts,
            ),
            _row(
                37, _on(9, 12), "payment", "repair", "-642.80", pair("375.40", "267.40")
            ),
            ActivityRow(
                id=UUID(int=38),
                date=_on(9, 8),
                account_name="Joint savings",
                person_id=None,
                kind="payment",
                budget_line="renovation",
                amount=Decimal("-3200.00"),
                shares=pair("1868.80", "1331.20"),
            ),
            _row(
                39, _on(9, 1), "payment", "mortgage", "-1798.65", mortgage.owner_parts
            ),
            deposit(40, _on(8, 25), alice, "1600.00"),
        ),
    )


EXAMPLE_HOUSE = example_house(ALICE, BOB)
