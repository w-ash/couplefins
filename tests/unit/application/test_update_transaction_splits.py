from datetime import UTC, datetime
from decimal import Decimal
import uuid

import pytest

from src.application.use_cases.transactions import SplitEntry, update_transaction_splits
from src.domain.exceptions import NotFoundError, PeriodFinalizedError, ValidationError
from tests.fixtures.factories import make_reconciliation_period, make_transaction
from tests.fixtures.mocks import make_mock_uow


def _splits(splits: list[SplitEntry] | None = None) -> list[SplitEntry]:
    return (
        splits
        if splits is not None
        else [SplitEntry(transaction_id=uuid.uuid4(), payer_percentage=70)]
    )


async def test_updates_single_transaction_split() -> None:
    uow = make_mock_uow()
    tx = make_transaction(payer_percentage=50)
    uow.transactions.get_by_ids.return_value = [tx]
    splits = _splits([SplitEntry(transaction_id=tx.id, payer_percentage=70)])

    result = await update_transaction_splits(uow, splits)

    assert result == 1
    uow.transactions.update_mutable_fields.assert_called_once()
    updated_tx = uow.transactions.update_mutable_fields.call_args[0][0]
    assert updated_tx.payer_percentage == 70
    assert updated_tx.id == tx.id
    uow.commit.assert_called_once()


async def test_updates_multiple_transactions_in_bulk() -> None:
    uow = make_mock_uow()
    tx1 = make_transaction(payer_percentage=50)
    tx2 = make_transaction(payer_percentage=50, amount=Decimal("-100.00"))

    uow.transactions.get_by_ids.return_value = [tx1, tx2]
    splits = _splits([
        SplitEntry(transaction_id=tx1.id, payer_percentage=60),
        SplitEntry(transaction_id=tx2.id, payer_percentage=80),
    ])

    result = await update_transaction_splits(uow, splits)

    assert result == 2
    assert uow.transactions.update_mutable_fields.call_count == 2
    uow.commit.assert_called_once()


async def test_rejects_empty_splits() -> None:
    uow = make_mock_uow()
    splits = _splits(splits=[])

    with pytest.raises(ValidationError, match="At least one"):
        await update_transaction_splits(uow, splits)


async def test_rejects_invalid_payer_percentage() -> None:
    uow = make_mock_uow()
    splits = _splits([SplitEntry(transaction_id=uuid.uuid4(), payer_percentage=150)])

    with pytest.raises(ValidationError, match="payer_percentage"):
        await update_transaction_splits(uow, splits)


async def test_rejects_negative_payer_percentage() -> None:
    uow = make_mock_uow()
    splits = _splits([SplitEntry(transaction_id=uuid.uuid4(), payer_percentage=-1)])

    with pytest.raises(ValidationError, match="payer_percentage"):
        await update_transaction_splits(uow, splits)


async def test_raises_not_found_for_missing_transaction() -> None:
    uow = make_mock_uow()
    uow.transactions.get_by_ids.return_value = []
    missing_id = uuid.uuid4()
    splits = _splits([SplitEntry(transaction_id=missing_id, payer_percentage=70)])

    with pytest.raises(NotFoundError, match=str(missing_id)):
        await update_transaction_splits(uow, splits)


async def test_rejects_update_to_finalized_period() -> None:
    uow = make_mock_uow()
    tx = make_transaction(payer_percentage=50)
    uow.transactions.get_by_ids.return_value = [tx]
    uow.reconciliation_periods.get_by_periods.return_value = [
        make_reconciliation_period(
            year=tx.date.year,
            month=tx.date.month,
            is_finalized=True,
            finalized_at=datetime.now(UTC),
        )
    ]
    splits = _splits([SplitEntry(transaction_id=tx.id, payer_percentage=70)])

    with pytest.raises(PeriodFinalizedError):
        await update_transaction_splits(uow, splits)


async def test_allows_boundary_percentages() -> None:
    uow = make_mock_uow()
    tx0 = make_transaction(payer_percentage=50)
    tx100 = make_transaction(payer_percentage=50)

    uow.transactions.get_by_ids.return_value = [tx0, tx100]
    splits = _splits([
        SplitEntry(transaction_id=tx0.id, payer_percentage=0),
        SplitEntry(transaction_id=tx100.id, payer_percentage=100),
    ])

    result = await update_transaction_splits(uow, splits)

    assert result == 2
    calls = uow.transactions.update_mutable_fields.call_args_list
    percentages = {call[0][0].payer_percentage for call in calls}
    assert percentages == {0, 100}


async def test_preserves_other_transaction_fields() -> None:
    uow = make_mock_uow()
    tx = make_transaction(
        merchant="Original Merchant",
        category="Dining Out",
        notes="Test notes",
        tags=("shared", "s50"),
        payer_percentage=50,
    )
    uow.transactions.get_by_ids.return_value = [tx]
    splits = _splits([SplitEntry(transaction_id=tx.id, payer_percentage=70)])

    await update_transaction_splits(uow, splits)

    updated_tx = uow.transactions.update_mutable_fields.call_args[0][0]
    assert updated_tx.merchant == "Original Merchant"
    assert updated_tx.category == "Dining Out"
    assert updated_tx.notes == "Test notes"
    assert updated_tx.tags == ("shared", "s50")
    assert updated_tx.payer_percentage == 70


# --- Edit attribution ---


async def test_edits_carry_edited_by_person_id() -> None:
    uow = make_mock_uow()
    tx = make_transaction(payer_percentage=50)
    uow.transactions.get_by_ids.return_value = [tx]
    person_id = uuid.uuid4()

    await update_transaction_splits(
        uow,
        splits=[SplitEntry(transaction_id=tx.id, payer_percentage=70)],
        edited_by_person_id=person_id,
    )

    edits = uow.transaction_edits.save_batch.call_args[0][0]
    assert len(edits) == 1
    assert edits[0].edited_by_person_id == person_id


async def test_rejects_a_joint_row() -> None:
    """US-JOINT-1: a joint row has no payer split; its owner shares split it."""
    uow = make_mock_uow()
    joint = make_transaction(joint=True)
    uow.transactions.get_by_ids.return_value = [joint]

    with pytest.raises(ValidationError, match="no payer split"):
        await update_transaction_splits(
            uow, _splits([SplitEntry(transaction_id=joint.id, payer_percentage=50)])
        )

    uow.transactions.update_mutable_fields.assert_not_called()
    uow.commit.assert_not_called()
