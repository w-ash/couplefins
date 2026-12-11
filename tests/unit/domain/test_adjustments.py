from datetime import date
from decimal import Decimal
import uuid

from attrs import evolve

from src.domain.export.adjustments import (
    compute_adjustments,
)
from tests.fixtures.factories import ALICE, BOB, make_transaction

ALICE_ADJ = evolve(ALICE, adjustment_account="Alice Adjustments")
BOB_ADJ = evolve(BOB, adjustment_account="Bob Adjustments")


def test_50_50_expense_payer_gets_credit() -> None:
    txs = [
        make_transaction(
            amount=Decimal("-100.00"),
            payer_person_id=ALICE_ADJ.id,
            payer_percentage=50,
        )
    ]

    alice_adj = compute_adjustments(txs, ALICE_ADJ)
    assert len(alice_adj) == 1
    assert alice_adj[0].amount == Decimal("50.00")  # credit for Bob's share

    bob_adj = compute_adjustments(txs, BOB_ADJ)
    assert len(bob_adj) == 1
    assert bob_adj[0].amount == Decimal("-50.00")  # debit for Bob's share


def test_70_30_split() -> None:
    txs = [
        make_transaction(
            amount=Decimal("-100.00"),
            payer_person_id=ALICE_ADJ.id,
            payer_percentage=70,
        )
    ]

    alice_adj = compute_adjustments(txs, ALICE_ADJ)
    assert alice_adj[0].amount == Decimal("30.00")  # Bob owes 30%

    bob_adj = compute_adjustments(txs, BOB_ADJ)
    assert bob_adj[0].amount == Decimal("-30.00")  # Bob owes 30%


def test_100_0_split_skips_zero_share() -> None:
    txs = [
        make_transaction(
            amount=Decimal("-100.00"),
            payer_person_id=ALICE_ADJ.id,
            payer_percentage=100,
        )
    ]

    alice_adj = compute_adjustments(txs, ALICE_ADJ)
    assert alice_adj == []

    bob_adj = compute_adjustments(txs, BOB_ADJ)
    assert bob_adj == []


def test_0_100_split_full_amount() -> None:
    txs = [
        make_transaction(
            amount=Decimal("-100.00"),
            payer_person_id=ALICE_ADJ.id,
            payer_percentage=0,
        )
    ]

    alice_adj = compute_adjustments(txs, ALICE_ADJ)
    assert alice_adj[0].amount == Decimal("100.00")

    bob_adj = compute_adjustments(txs, BOB_ADJ)
    assert bob_adj[0].amount == Decimal("-100.00")


def test_refund_inverts_signs() -> None:
    txs = [
        make_transaction(
            amount=Decimal("20.00"),  # refund
            payer_person_id=ALICE_ADJ.id,
            payer_percentage=50,
        )
    ]

    alice_adj = compute_adjustments(txs, ALICE_ADJ)
    assert alice_adj[0].amount == Decimal("-10.00")  # payer gets debit for refund

    bob_adj = compute_adjustments(txs, BOB_ADJ)
    assert bob_adj[0].amount == Decimal("10.00")  # non-payer gets credit for refund


def test_dedup_ids_are_deterministic() -> None:
    tx_id = uuid.uuid4()
    txs = [
        make_transaction(
            id=tx_id, amount=Decimal("-100.00"), payer_person_id=ALICE_ADJ.id
        )
    ]

    first = compute_adjustments(txs, ALICE_ADJ)
    second = compute_adjustments(txs, ALICE_ADJ)
    assert first[0].dedup_id == second[0].dedup_id


def test_dedup_ids_differ_per_person() -> None:
    tx_id = uuid.uuid4()
    txs = [
        make_transaction(
            id=tx_id, amount=Decimal("-100.00"), payer_person_id=ALICE_ADJ.id
        )
    ]

    alice_adj = compute_adjustments(txs, ALICE_ADJ)
    bob_adj = compute_adjustments(txs, BOB_ADJ)
    assert alice_adj[0].dedup_id != bob_adj[0].dedup_id


def test_empty_transactions() -> None:
    assert compute_adjustments([], ALICE_ADJ) == []


def test_rounding_fractional_cents() -> None:
    txs = [
        make_transaction(
            amount=Decimal("-33.33"),
            payer_person_id=ALICE_ADJ.id,
            payer_percentage=50,
        )
    ]

    adj = compute_adjustments(txs, ALICE_ADJ)
    # 33.33 * 50/100 = 16.665 → payer rounds to 16.67, other gets remainder 16.66
    assert adj[0].amount == Decimal("16.66")


def test_deterministic_sort_order() -> None:
    txs = [
        make_transaction(
            date=date(2026, 1, 20),
            merchant="Zebra",
            amount=Decimal("-10.00"),
            payer_person_id=ALICE_ADJ.id,
        ),
        make_transaction(
            date=date(2026, 1, 10),
            merchant="Apple",
            amount=Decimal("-20.00"),
            payer_person_id=ALICE_ADJ.id,
        ),
        make_transaction(
            date=date(2026, 1, 10),
            merchant="Apple",
            category="Groceries",
            amount=Decimal("-15.00"),
            payer_person_id=ALICE_ADJ.id,
        ),
    ]

    adj = compute_adjustments(txs, ALICE_ADJ)
    assert adj[0].date == date(2026, 1, 10)
    assert adj[0].merchant == "Apple"
    assert adj[1].date == date(2026, 1, 10)
    assert adj[1].merchant == "Apple"
    assert adj[1].category == "Groceries"
    assert adj[2].date == date(2026, 1, 20)


def test_mixed_expenses_and_refunds() -> None:
    txs = [
        make_transaction(
            amount=Decimal("-100.00"),
            payer_person_id=ALICE_ADJ.id,
            payer_percentage=50,
        ),
        make_transaction(
            amount=Decimal("20.00"),  # refund
            payer_person_id=ALICE_ADJ.id,
            payer_percentage=50,
        ),
    ]

    adj = compute_adjustments(txs, ALICE_ADJ)
    assert len(adj) == 2
    credits = sum(a.amount for a in adj if a.amount > 0)
    debits = sum(a.amount for a in adj if a.amount < 0)
    assert credits == Decimal("50.00")
    assert debits == Decimal("-10.00")


def test_non_household_transactions_skipped() -> None:
    txs = [
        make_transaction(
            amount=Decimal("-100.00"),
            payer_person_id=ALICE_ADJ.id,
            payer_percentage=100,
            household=False,
        )
    ]

    assert compute_adjustments(txs, ALICE_ADJ) == []


def test_account_comes_from_target_person() -> None:
    txs = [make_transaction(amount=Decimal("-100.00"), payer_person_id=ALICE_ADJ.id)]

    alice_adj = compute_adjustments(txs, ALICE_ADJ)
    assert alice_adj[0].account == "Alice Adjustments"

    bob_adj = compute_adjustments(txs, BOB_ADJ)
    assert bob_adj[0].account == "Bob Adjustments"


def test_excluded_transactions_produce_no_adjustments() -> None:
    txs = [
        make_transaction(
            amount=Decimal("-100.00"),
            payer_person_id=ALICE_ADJ.id,
            payer_percentage=50,
            is_excluded=True,
        )
    ]

    assert compute_adjustments(txs, ALICE_ADJ) == []


# --- Zero-sum invariant ---


def _assert_zero_sum(txs: list) -> None:
    """Helper: both persons' adjustments must sum to zero."""
    total = sum(
        (
            a.amount
            for a in compute_adjustments(txs, ALICE_ADJ)
            + compute_adjustments(txs, BOB_ADJ)
        ),
        Decimal(0),
    )
    assert total == 0


def test_zero_sum_single_expense() -> None:
    txs = [
        make_transaction(
            amount=Decimal("-100.00"),
            payer_person_id=ALICE_ADJ.id,
            payer_percentage=50,
        )
    ]
    _assert_zero_sum(txs)


def test_zero_sum_mixed_splits_and_payers() -> None:
    txs = [
        make_transaction(
            amount=Decimal("-100.00"),
            payer_person_id=ALICE_ADJ.id,
            payer_percentage=70,
        ),
        make_transaction(
            amount=Decimal("-55.50"),
            payer_person_id=BOB_ADJ.id,
            payer_percentage=30,
        ),
        make_transaction(
            amount=Decimal("20.00"),  # refund
            payer_person_id=ALICE_ADJ.id,
            payer_percentage=50,
        ),
        make_transaction(
            amount=Decimal("-33.33"),
            payer_person_id=BOB_ADJ.id,
            payer_percentage=0,  # spotted
        ),
    ]
    _assert_zero_sum(txs)


def test_zero_sum_odd_penny_rounding() -> None:
    txs = [
        make_transaction(
            amount=Decimal("-1.01"),
            payer_person_id=ALICE_ADJ.id,
            payer_percentage=33,
        ),
        make_transaction(
            amount=Decimal("-7.77"),
            payer_person_id=BOB_ADJ.id,
            payer_percentage=67,
        ),
    ]
    _assert_zero_sum(txs)


def test_joint_rows_get_no_adjustment() -> None:
    joint = make_transaction(joint=True, amount=Decimal("-100.00"))
    joint_split = evolve(joint, id=uuid.uuid4(), payer_percentage=50)

    assert compute_adjustments([joint, joint_split], ALICE_ADJ) == []
    assert compute_adjustments([joint, joint_split], BOB_ADJ) == []
