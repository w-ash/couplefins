from datetime import UTC, date, datetime
from decimal import Decimal
import uuid

import pytest

from src.application.use_cases.record_settlement import (
    RecordSettlementCommand,
    RecordSettlementUseCase,
)
from src.domain.entities.settlement_transaction_link import SettlementTransactionLink
from src.domain.exceptions import (
    NotFoundError,
    PeriodFinalizedError,
    ValidationError,
)
from tests.fixtures.factories import (
    ALICE,
    BOB,
    make_reconciliation_period,
    make_transaction,
)
from tests.fixtures.mocks import make_mock_uow, set_passthrough_save


class TestRecordSettlement:
    async def test_records_settlement(self) -> None:
        uow = make_mock_uow()
        uow.persons.get_by_ids.return_value = [ALICE, BOB]
        set_passthrough_save(uow)

        command = RecordSettlementCommand(
            amount=Decimal("50.00"),
            from_person_id=ALICE.id,
            to_person_id=BOB.id,
            method="Venmo",
        )
        result = await RecordSettlementUseCase().execute(command, uow)
        assert result.settlement.amount == Decimal("50.00")
        assert result.settlement.method == "Venmo"
        assert result.settlement.is_waived is False
        uow.settlements.save.assert_called_once()
        uow.commit.assert_called_once()

    async def test_same_person_raises_validation_error(self) -> None:
        uow = make_mock_uow()
        command = RecordSettlementCommand(
            amount=Decimal("50.00"),
            from_person_id=ALICE.id,
            to_person_id=ALICE.id,
            method="Venmo",
        )
        with pytest.raises(ValidationError, match="must differ"):
            await RecordSettlementUseCase().execute(command, uow)

    async def test_person_not_found_raises(self) -> None:
        uow = make_mock_uow()
        uow.persons.get_by_ids.return_value = []

        command = RecordSettlementCommand(
            amount=Decimal("50.00"),
            from_person_id=ALICE.id,
            to_person_id=BOB.id,
            method="Venmo",
        )
        with pytest.raises(NotFoundError):
            await RecordSettlementUseCase().execute(command, uow)

    async def test_links_transactions(self) -> None:
        tx = make_transaction(payer_person_id=ALICE.id)
        uow = make_mock_uow()
        uow.persons.get_by_ids.return_value = [ALICE, BOB]
        uow.persons.get_all.return_value = [ALICE, BOB]
        set_passthrough_save(uow)
        uow.transactions.get_by_ids.return_value = [tx]
        uow.transactions.update_mutable_fields.return_value = tx

        command = RecordSettlementCommand(
            amount=Decimal("50.00"),
            from_person_id=ALICE.id,
            to_person_id=BOB.id,
            method="Venmo",
            linked_transaction_ids=[tx.id],
        )
        await RecordSettlementUseCase().execute(command, uow)
        uow.settlement_transaction_links.save_batch.assert_called_once()
        uow.transactions.update_mutable_fields.assert_called_once()

    async def test_links_nonexistent_transaction_raises(self) -> None:
        uow = make_mock_uow()
        uow.persons.get_by_ids.return_value = [ALICE, BOB]
        uow.transactions.get_by_ids.return_value = []

        command = RecordSettlementCommand(
            amount=Decimal("50.00"),
            from_person_id=ALICE.id,
            to_person_id=BOB.id,
            method="Venmo",
            linked_transaction_ids=[make_transaction().id],
        )
        with pytest.raises(NotFoundError, match=r"Transaction .* not found"):
            await RecordSettlementUseCase().execute(command, uow)

    async def test_rejects_already_linked_transaction(self) -> None:
        tx = make_transaction(payer_person_id=ALICE.id)
        uow = make_mock_uow()
        uow.persons.get_by_ids.return_value = [ALICE, BOB]
        uow.transactions.get_by_ids.return_value = [tx]
        uow.settlement_transaction_links.get_by_transaction_ids.return_value = [
            SettlementTransactionLink(
                id=uuid.uuid4(), settlement_id=uuid.uuid4(), transaction_id=tx.id
            )
        ]

        command = RecordSettlementCommand(
            amount=Decimal("50.00"),
            from_person_id=ALICE.id,
            to_person_id=BOB.id,
            method="Venmo",
            linked_transaction_ids=[tx.id],
        )
        with pytest.raises(ValidationError, match="already linked"):
            await RecordSettlementUseCase().execute(command, uow)

    async def test_rejects_all_same_person_links(self) -> None:
        tx1 = make_transaction(payer_person_id=ALICE.id)
        tx2 = make_transaction(payer_person_id=ALICE.id)
        uow = make_mock_uow()
        uow.persons.get_by_ids.return_value = [ALICE, BOB]
        uow.transactions.get_by_ids.return_value = [tx1, tx2]

        command = RecordSettlementCommand(
            amount=Decimal("50.00"),
            from_person_id=ALICE.id,
            to_person_id=BOB.id,
            method="Venmo",
            linked_transaction_ids=[tx1.id, tx2.id],
        )
        with pytest.raises(ValidationError, match="same person"):
            await RecordSettlementUseCase().execute(command, uow)

    async def test_allows_mixed_person_links(self) -> None:
        # Real transfer legs: sender's leg negative, recipient's positive.
        tx1 = make_transaction(payer_person_id=ALICE.id)
        tx2 = make_transaction(payer_person_id=BOB.id, amount=Decimal("50.00"))
        uow = make_mock_uow()
        uow.persons.get_by_ids.return_value = [ALICE, BOB]
        uow.persons.get_all.return_value = [ALICE, BOB]
        set_passthrough_save(uow)
        uow.transactions.get_by_ids.return_value = [tx1, tx2]
        uow.transactions.update_mutable_fields.return_value = tx1

        command = RecordSettlementCommand(
            amount=Decimal("50.00"),
            from_person_id=ALICE.id,
            to_person_id=BOB.id,
            method="Venmo",
            linked_transaction_ids=[tx1.id, tx2.id],
        )
        result = await RecordSettlementUseCase().execute(command, uow)
        assert result.settlement.amount == Decimal("50.00")

    async def test_derived_direction_overrides_stated(self) -> None:
        """Regression: the outstanding balance pointed at Bob, but the legs
        show Alice sent the money — the stored direction is Alice → Bob."""
        sent = make_transaction(payer_person_id=ALICE.id, amount=Decimal("-1500.00"))
        received = make_transaction(payer_person_id=BOB.id, amount=Decimal("1500.00"))
        uow = make_mock_uow()
        uow.persons.get_by_ids.return_value = [ALICE, BOB]
        uow.persons.get_all.return_value = [ALICE, BOB]
        set_passthrough_save(uow)
        uow.transactions.get_by_ids.return_value = [sent, received]
        uow.transactions.update_mutable_fields.return_value = sent

        command = RecordSettlementCommand(
            amount=Decimal("1500.00"),
            from_person_id=BOB.id,
            to_person_id=ALICE.id,
            method="Venmo",
            linked_transaction_ids=[sent.id, received.id],
        )
        result = await RecordSettlementUseCase().execute(command, uow)
        assert result.settlement.from_person_id == ALICE.id
        assert result.settlement.to_person_id == BOB.id

    @pytest.mark.parametrize("sign", [Decimal(-1), Decimal(1)])
    async def test_single_leg_derives_both_sides(self, sign: Decimal) -> None:
        tx = make_transaction(payer_person_id=ALICE.id, amount=sign * 50)
        uow = make_mock_uow()
        uow.persons.get_by_ids.return_value = [ALICE, BOB]
        uow.persons.get_all.return_value = [ALICE, BOB]
        set_passthrough_save(uow)
        uow.transactions.get_by_ids.return_value = [tx]
        uow.transactions.update_mutable_fields.return_value = tx

        command = RecordSettlementCommand(
            amount=Decimal("50.00"),
            # Stated backwards on purpose — the leg decides.
            from_person_id=BOB.id,
            to_person_id=ALICE.id,
            method="Venmo",
            linked_transaction_ids=[tx.id],
        )
        result = await RecordSettlementUseCase().execute(command, uow)
        expected_from = ALICE.id if sign < 0 else BOB.id
        expected_to = BOB.id if sign < 0 else ALICE.id
        assert result.settlement.from_person_id == expected_from
        assert result.settlement.to_person_id == expected_to

    async def test_contradictory_legs_rejected(self) -> None:
        # Two negative legs from different payers — two senders.
        tx1 = make_transaction(payer_person_id=ALICE.id)
        tx2 = make_transaction(payer_person_id=BOB.id)
        uow = make_mock_uow()
        uow.persons.get_by_ids.return_value = [ALICE, BOB]
        uow.persons.get_all.return_value = [ALICE, BOB]
        uow.transactions.get_by_ids.return_value = [tx1, tx2]

        command = RecordSettlementCommand(
            amount=Decimal("50.00"),
            from_person_id=ALICE.id,
            to_person_id=BOB.id,
            method="Venmo",
            linked_transaction_ids=[tx1.id, tx2.id],
        )
        with pytest.raises(ValidationError, match="contradictory"):
            await RecordSettlementUseCase().execute(command, uow)
        uow.settlements.save.assert_not_called()

    async def test_legless_recording_keeps_stated_direction(self) -> None:
        uow = make_mock_uow()
        uow.persons.get_by_ids.return_value = [ALICE, BOB]
        set_passthrough_save(uow)

        command = RecordSettlementCommand(
            amount=Decimal("50.00"),
            from_person_id=BOB.id,
            to_person_id=ALICE.id,
            method="Cash",
        )
        result = await RecordSettlementUseCase().execute(command, uow)
        assert result.settlement.from_person_id == BOB.id
        assert result.settlement.to_person_id == ALICE.id


async def test_default_portion_covers_settled_at_month() -> None:
    uow = make_mock_uow()
    uow.persons.get_by_ids.return_value = [ALICE, BOB]
    set_passthrough_save(uow)

    command = RecordSettlementCommand(
        amount=Decimal("50.00"),
        from_person_id=ALICE.id,
        to_person_id=BOB.id,
        method="Venmo",
        settled_at=datetime(2026, 3, 9, tzinfo=UTC),
    )
    await RecordSettlementUseCase().execute(command, uow)
    portions = uow.settlement_portions.save_batch.call_args.args[0]
    assert [(p.year, p.month, p.amount) for p in portions] == [
        (2026, 3, Decimal("50.00"))
    ]


async def test_covered_months_become_stored_portions() -> None:
    uow = make_mock_uow()
    uow.persons.get_by_ids.return_value = [ALICE, BOB]
    set_passthrough_save(uow)

    command = RecordSettlementCommand(
        amount=Decimal("90.00"),
        from_person_id=ALICE.id,
        to_person_id=BOB.id,
        method="Venmo",
        covered_months=[(2026, 1), (2026, 2)],
    )
    await RecordSettlementUseCase().execute(command, uow)
    portions = uow.settlement_portions.save_batch.call_args.args[0]
    # No charges in the mock ledger, so the whole amount lands on the
    # newest covered month.
    assert [(p.year, p.month, p.amount) for p in portions] == [
        (2026, 2, Decimal("90.00"))
    ]


def test_invalid_covered_month_raises() -> None:
    with pytest.raises(ValueError, match="month must be 1-12"):
        RecordSettlementCommand(
            amount=Decimal("50.00"),
            from_person_id=ALICE.id,
            to_person_id=BOB.id,
            method="Venmo",
            covered_months=[(2026, 13)],
        )


async def test_record_allowed_on_finalized_covered_month() -> None:
    """Lock Month freezes transactions, not payments: recording a settlement
    covering a locked month succeeds when nothing is linked."""
    uow = make_mock_uow()
    uow.persons.get_by_ids.return_value = [ALICE, BOB]
    uow.reconciliation_periods.get_by_periods.return_value = [
        make_reconciliation_period(year=2026, month=1, is_finalized=True)
    ]
    set_passthrough_save(uow)

    command = RecordSettlementCommand(
        amount=Decimal("50.00"),
        from_person_id=ALICE.id,
        to_person_id=BOB.id,
        method="Venmo",
        covered_months=[(2026, 1)],
    )
    result = await RecordSettlementUseCase().execute(command, uow)
    assert result.settlement.amount == Decimal("50.00")
    uow.settlements.save.assert_called_once()


async def test_finalized_linked_transaction_month_raises() -> None:
    # Feb settlement linking a Jan transaction while Jan is locked.
    tx = make_transaction(date=date(2026, 1, 30), payer_person_id=ALICE.id)
    uow = make_mock_uow()
    uow.persons.get_by_ids.return_value = [ALICE, BOB]
    uow.transactions.get_by_ids.return_value = [tx]
    uow.reconciliation_periods.get_by_periods.return_value = [
        make_reconciliation_period(year=2026, month=1, is_finalized=True)
    ]

    command = RecordSettlementCommand(
        amount=Decimal("50.00"),
        from_person_id=ALICE.id,
        to_person_id=BOB.id,
        method="Venmo",
        linked_transaction_ids=[tx.id],
    )
    with pytest.raises(PeriodFinalizedError):
        await RecordSettlementUseCase().execute(command, uow)
    uow.settlements.save.assert_not_called()


async def test_amount_quantized_to_cents() -> None:
    uow = make_mock_uow()
    uow.persons.get_by_ids.return_value = [ALICE, BOB]
    set_passthrough_save(uow)

    # Float dust from a frontend float sum must not persist.
    command = RecordSettlementCommand(
        amount=Decimal("20.369999999999997"),
        from_person_id=ALICE.id,
        to_person_id=BOB.id,
        method="Venmo",
    )
    assert command.amount == Decimal("20.37")

    result = await RecordSettlementUseCase().execute(command, uow)
    assert result.settlement.amount == Decimal("20.37")


async def test_a_joint_account_row_cannot_be_a_leg() -> None:
    uow = make_mock_uow()
    uow.persons.get_by_ids.return_value = [ALICE, BOB]
    joint = make_transaction(joint=True)
    uow.transactions.get_by_ids.return_value = [joint]

    command = RecordSettlementCommand(
        amount=Decimal("50.00"),
        from_person_id=ALICE.id,
        to_person_id=BOB.id,
        method="Venmo",
        linked_transaction_ids=[joint.id],
    )
    with pytest.raises(ValidationError, match="joint-account row"):
        await RecordSettlementUseCase().execute(command, uow)

    uow.settlements.save.assert_not_called()
