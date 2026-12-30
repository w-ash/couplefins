"""`as_joint_row`: the one transform behind importing a row on a joint label
and marking a label joint (US-IMPORT-5, US-ACCOUNT-1)."""

from decimal import Decimal
from uuid import UUID

import pytest

from src.domain.entities.account import joint_account_id
from src.domain.entities.transaction import Transaction
from src.domain.exceptions import ValidationError
from src.domain.filters import is_joint_row
from src.domain.joint import (
    NOT_A_SETTLEMENT_LEG,
    as_joint_row,
    as_personal_row,
    reject_joint_rows,
    reject_rows_without_payer_split,
)
from tests.fixtures.factories import ALICE, BOB, make_transaction

JOINT_ID = joint_account_id("Joint Checking")


def test_the_row_loses_its_payer_and_leaves_settlement() -> None:
    tx = make_transaction(payer_person_id=ALICE.id, household=False, is_settlement=True)

    joint = as_joint_row(
        tx, account_id=JOINT_ID, persons=(ALICE, BOB), carry_split=False
    )

    assert is_joint_row(joint)
    assert joint.account_id == JOINT_ID
    assert (joint.payer_percentage, joint.household, joint.is_settlement) == (
        100,
        True,
        False,
    )


@pytest.mark.parametrize(
    ("carry_split", "expected"), [(True, {BOB.id: 30, ALICE.id: 70}), (False, None)]
)
def test_a_hand_set_split_carries_only_when_asked(
    carry_split: bool, expected: dict[UUID, int] | None
) -> None:
    tx = make_transaction(payer_person_id=BOB.id, payer_percentage=30)

    joint = as_joint_row(
        tx, account_id=JOINT_ID, persons=(ALICE, BOB), carry_split=carry_split
    )

    assert joint.owner_shares == expected


def test_an_unsplit_row_carries_no_owner_shares() -> None:
    tx = make_transaction(payer_person_id=BOB.id, payer_percentage=100)

    joint = as_joint_row(
        tx, account_id=JOINT_ID, persons=(ALICE, BOB), carry_split=True
    )

    assert joint.owner_shares is None


@pytest.mark.parametrize(
    ("amount", "expected"), [("1500.00", BOB.id), ("-1500.00", None)]
)
def test_money_in_names_the_one_person_its_text_names(
    amount: str, expected: UUID | None
) -> None:
    tx = make_transaction(
        payer_person_id=ALICE.id,
        amount=Decimal(amount),
        original_statement="TRANSFER FROM BOB",
    )

    joint = as_joint_row(
        tx, account_id=JOINT_ID, persons=(ALICE, BOB), carry_split=True
    )

    assert joint.depositor_person_id == expected


def test_reject_joint_rows_names_the_reason() -> None:
    rows = [make_transaction(), make_transaction(joint=True)]

    with pytest.raises(ValidationError, match="settlement leg"):
        reject_joint_rows(rows, NOT_A_SETTLEMENT_LEG)


def test_reject_joint_rows_passes_personal_rows() -> None:
    reject_joint_rows([make_transaction(), make_transaction()], NOT_A_SETTLEMENT_LEG)


@pytest.mark.parametrize(
    "row", [make_transaction(joint=True), make_transaction(tags=("joint",))]
)
def test_a_joint_row_or_an_advance_takes_no_payer_split(row: Transaction) -> None:
    with pytest.raises(ValidationError, match="no payer split"):
        reject_rows_without_payer_split([make_transaction(), row])


def test_unmarking_an_account_leaves_a_tagged_row_an_unsplit_advance() -> None:
    joint = make_transaction(
        joint=True, tags=("joint",), owner_shares={ALICE.id: 30, BOB.id: 70}
    )

    tx = as_personal_row(joint, ALICE.id)

    assert (tx.payer_person_id, tx.household, tx.payer_percentage) == (
        ALICE.id,
        True,
        100,
    )
