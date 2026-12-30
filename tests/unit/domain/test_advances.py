"""What the joint account owes each owner for their advances."""

from decimal import Decimal
from uuid import UUID

import pytest

from src.domain.advances import (
    OwnerAdvances,
    check_repays_labels,
    compute_advances,
    is_uncounted_advance,
    with_advance_split,
)
from src.domain.entities.transaction import Transaction
from src.domain.filters import (
    exclude_non_spending,
    is_advance_row,
    is_split_relevant,
)
from src.domain.pots import compute_owner_funds, compute_pot_balances
from src.domain.spending_lens import HouseholdLens, PersonalLens, total_spending
from tests.fixtures.factories import (
    ALICE,
    BOB,
    COUPLE_IDS,
    make_person,
    make_transaction,
)

TRANSFER = frozenset({"Transfer"})


def _bought(payer: UUID, amount: str, **overrides: object) -> Transaction:
    return make_transaction(**{
        "payer_person_id": payer,
        "payer_percentage": 100,
        "tags": ("joint",),
        "amount": Decimal(amount),
        **overrides,
    })


def _repaid(amount: str, *tags: str) -> Transaction:
    return make_transaction(
        joint=True, category="Transfer", amount=Decimal(amount), tags=tags
    )


def _advances(*rows: Transaction) -> dict[UUID, tuple[Decimal, Decimal, Decimal]]:
    result: tuple[OwnerAdvances, ...] = compute_advances(rows, (ALICE, BOB), TRANSFER)
    assert [a.person_id for a in result] == [ALICE.id, BOB.id]
    return {a.person_id: (a.advanced, a.repaid, a.owed) for a in result}


def _money(*values: str) -> tuple[Decimal, ...]:
    return tuple(map(Decimal, values))


@pytest.mark.parametrize(
    ("repayments", "repaid", "owed"),
    [
        ((), "0", "500"),
        (("-200",), "200", "300"),
        (("-500",), "500", "0"),
        (("-650",), "650", "-150"),
    ],
)
def test_repayments_lower_what_is_owed(
    repayments: tuple[str, ...], repaid: str, owed: str
) -> None:
    rows = [_repaid(a, "repays:alice") for a in repayments]

    result = _advances(_bought(ALICE.id, "-500"), *rows)

    assert result[ALICE.id] == _money("500", repaid, owed)
    assert result[BOB.id] == _money("0", "0", "0")


def test_a_refund_lowers_what_was_advanced() -> None:
    result = _advances(_bought(ALICE.id, "-90"), _bought(ALICE.id, "30"))

    assert result[ALICE.id] == _money("60", "0", "60")


@pytest.mark.parametrize(
    "row",
    [
        _bought(ALICE.id, "-90", is_excluded=True),
        _bought(ALICE.id, "-90", category="Transfer"),
        _bought(ALICE.id, "-90", tags=("shared",)),
        _repaid("-90", "repays:carol"),
        _repaid("-90"),
    ],
)
def test_rows_that_change_no_advance(row: Transaction) -> None:
    assert _advances(row)[ALICE.id] == _money("0", "0", "0")


def test_an_advance_takes_the_household_unsplit_fields_and_leaves_settlement() -> None:
    row = with_advance_split(
        _bought(ALICE.id, "-90", payer_percentage=50, household=False)
    )

    assert (row.household, row.payer_percentage) == (True, 100)
    assert not is_split_relevant(row)


def test_other_rows_keep_their_split() -> None:
    row = make_transaction(payer_percentage=70)

    assert with_advance_split(row) is row


def test_a_label_must_name_an_owner() -> None:
    check_repays_labels(("shared", "repays:alice"), (ALICE, BOB))

    with pytest.raises(ValueError, match="use repays:alice or repays:bob"):
        check_repays_labels(("repays:carol",), (ALICE, BOB))


def test_an_advance_and_its_repayment_spend_once() -> None:
    """One purchase of spending, half each, whatever the repayment's category."""
    repayment = make_transaction(
        joint=True, category="Check", amount=Decimal(-600), tags=("repays:alice",)
    )
    spending = exclude_non_spending([_bought(ALICE.id, "-600"), repayment], TRANSFER)

    assert total_spending(HouseholdLens(), spending) == 600
    for person in COUPLE_IDS:
        assert total_spending(PersonalLens(person, COUPLE_IDS), spending) == 300


def test_a_repayment_spends_the_joint_accounts_deposits() -> None:
    """What the owners have left unspent equals what the account holds, as if
    it had paid the shop itself."""
    deposit = make_transaction(
        joint=True, amount=Decimal(1000), depositor_person_id=ALICE.id, tags=()
    )
    rows = [deposit, _repaid("-500", "repays:bob")]

    funds = compute_owner_funds(rows, COUPLE_IDS, TRANSFER)
    [pot] = compute_pot_balances(rows)

    assert [f.unspent for f in funds] == [750, -250]
    assert sum(f.unspent for f in funds) == pot.balance


def test_an_advance_in_a_transfer_category_is_uncounted() -> None:
    assert is_uncounted_advance(_bought(BOB.id, "-9", category="Transfer"), TRANSFER)
    assert not is_uncounted_advance(_bought(BOB.id, "-9"), TRANSFER)
    assert not is_uncounted_advance(_repaid("-9", "repays:bob"), TRANSFER)


def test_a_label_uses_the_slug_of_the_name() -> None:
    jose = make_person(name="José Luis")
    row = _repaid("-500", "repays:jose-luis")

    check_repays_labels(row.tags, (jose, BOB))
    [advances, _] = compute_advances([row], (jose, BOB), TRANSFER)

    assert advances.repaid == 500


def test_one_row_repays_one_owner() -> None:
    with pytest.raises(ValueError, match="one repays: tag"):
        check_repays_labels(("repays:alice", "repays:bob"), (ALICE, BOB))


def test_money_sent_back_after_an_overpayment_is_no_deposit() -> None:
    """It reverses the repayment by owner shares, even when its text names
    the owner who sent it."""
    back = make_transaction(
        joint=True,
        amount=Decimal(50),
        tags=("repays:bob",),
        depositor_person_id=BOB.id,
    )
    rows = [_repaid("-550", "repays:bob"), back]

    funds = compute_owner_funds(rows, COUPLE_IDS, TRANSFER)

    assert [(f.deposits, f.share_of_payments) for f in funds] == [(0, 250), (0, 250)]
    assert _advances(*rows)[BOB.id] == _money("0", "500", "-500")


def test_a_settlement_tagged_joint_is_no_advance() -> None:
    row = _bought(ALICE.id, "-90", is_settlement=True)

    assert not is_advance_row(row)
    assert _advances(row)[ALICE.id] == _money("0", "0", "0")
