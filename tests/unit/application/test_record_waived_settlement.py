from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import UUID

import pytest

from src.application.use_cases.record_waived_settlement import (
    RecordWaivedSettlementCommand,
    RecordWaivedSettlementUseCase,
)
from src.domain.entities.person import Person
from src.domain.exceptions import NotFoundError, ValidationError
from tests.fixtures.factories import (
    ALICE,
    BOB,
    make_category,
    make_category_group,
    make_reconciliation_period,
    make_settlement,
    make_settlement_portion,
    make_transaction,
    make_upload,
)
from tests.fixtures.mocks import make_mock_uow, set_passthrough_save


def _setup_uow(
    *,
    transactions: list | None = None,
    settlements: list | None = None,
    portions: list | None = None,
    uploads_for: list[UUID] | None = None,
) -> AsyncMock:
    group = make_category_group()
    uow = make_mock_uow(
        persons=[ALICE, BOB],
        transactions=transactions or [],
        settlements=settlements or [],
        portions=portions or [],
        groups=[group],
        categories=[make_category(group_id=group.id)],
    )
    uow.settlement_transaction_links.get_by_settlement_ids.return_value = []
    uow.uploads.get_by_person_ids_with_transactions_in_date_range.return_value = [
        make_upload(person_id=pid) for pid in (uploads_for or [ALICE.id, BOB.id])
    ]
    set_passthrough_save(uow)
    return uow


class TestRecordWaivedSettlement:
    async def test_waiver_persists_outstanding_balance(self) -> None:
        # Alice paid $100 at 50/50 → Bob owes Alice $50.
        tx = make_transaction(
            date=date(2026, 1, 15),
            payer_person_id=ALICE.id,
            amount=Decimal("-100.00"),
            payer_percentage=50,
        )
        uow = _setup_uow(transactions=[tx])

        command = RecordWaivedSettlementCommand(
            from_person_id=BOB.id,
            to_person_id=ALICE.id,
            notes="Waived",
        )
        result = await RecordWaivedSettlementUseCase().execute(command, uow)

        assert result.settlement.amount == Decimal("50.00")
        assert result.settlement.is_waived is True
        assert result.settlement.method is None
        assert result.warnings == []
        uow.settlements.save.assert_called_once()
        # The waiver's portions cover the open month.
        portions = uow.settlement_portions.save_batch.call_args.args[0]
        assert [(p.year, p.month, p.amount) for p in portions] == [
            (2026, 1, Decimal("50.00"))
        ]

    async def test_waive_covers_multiple_months(self) -> None:
        """Waive applies to the total outstanding across all months, with
        one portion per open month."""
        txs = [
            make_transaction(
                date=date(2026, 1, 15),
                payer_person_id=ALICE.id,
                amount=Decimal("-100.00"),
                payer_percentage=50,
            ),
            make_transaction(
                date=date(2026, 2, 10),
                payer_person_id=ALICE.id,
                amount=Decimal("-60.00"),
                payer_percentage=50,
            ),
        ]
        uow = _setup_uow(transactions=txs)

        command = RecordWaivedSettlementCommand(
            from_person_id=BOB.id,
            to_person_id=ALICE.id,
        )
        result = await RecordWaivedSettlementUseCase().execute(command, uow)

        # $50 (January) + $30 (February) outstanding, waived in one record.
        assert result.settlement.amount == Decimal("80.00")
        assert result.settlement.is_waived is True
        portions = uow.settlement_portions.save_batch.call_args.args[0]
        assert [(p.year, p.month, p.amount) for p in portions] == [
            (2026, 1, Decimal("50.00")),
            (2026, 2, Decimal("30.00")),
        ]

    async def test_waive_after_partial_payment_persists_remainder(self) -> None:
        tx = make_transaction(
            date=date(2026, 1, 15),
            payer_person_id=ALICE.id,
            amount=Decimal("-100.00"),
            payer_percentage=50,
        )
        # Bob already paid $30 of the $50 he owes, covering January.
        payment = make_settlement(
            amount=Decimal("30.00"),
            from_person_id=BOB.id,
            to_person_id=ALICE.id,
            settled_at=datetime(2026, 2, 1, tzinfo=UTC),
        )
        portion = make_settlement_portion(
            settlement_id=payment.id, year=2026, month=1, amount=Decimal("30.00")
        )
        uow = _setup_uow(transactions=[tx], settlements=[payment], portions=[portion])

        command = RecordWaivedSettlementCommand(
            from_person_id=BOB.id,
            to_person_id=ALICE.id,
        )
        result = await RecordWaivedSettlementUseCase().execute(command, uow)

        assert result.settlement.amount == Decimal("20.00")
        assert result.settlement.is_waived is True

    async def test_waive_zero_balance_raises(self) -> None:
        uow = _setup_uow()

        command = RecordWaivedSettlementCommand(
            from_person_id=BOB.id,
            to_person_id=ALICE.id,
        )
        with pytest.raises(ValidationError, match="already settled"):
            await RecordWaivedSettlementUseCase().execute(command, uow)
        uow.settlements.save.assert_not_called()

    async def test_waive_wrong_direction_raises(self) -> None:
        # Bob owes Alice — waiving Alice→Bob is the wrong direction.
        tx = make_transaction(
            payer_person_id=ALICE.id,
            amount=Decimal("-100.00"),
            payer_percentage=50,
        )
        uow = _setup_uow(transactions=[tx])

        command = RecordWaivedSettlementCommand(
            from_person_id=ALICE.id,
            to_person_id=BOB.id,
        )
        with pytest.raises(ValidationError, match="direction"):
            await RecordWaivedSettlementUseCase().execute(command, uow)
        uow.settlements.save.assert_not_called()

    async def test_missing_upload_in_newest_open_month_adds_warning(self) -> None:
        tx = make_transaction(
            date=date(2026, 2, 10),
            payer_person_id=ALICE.id,
            amount=Decimal("-100.00"),
            payer_percentage=50,
        )
        uow = _setup_uow(transactions=[tx], uploads_for=[ALICE.id])

        command = RecordWaivedSettlementCommand(
            from_person_id=BOB.id,
            to_person_id=ALICE.id,
        )
        result = await RecordWaivedSettlementUseCase().execute(command, uow)

        assert result.settlement.is_waived is True
        assert any("No upload from Bob" in w for w in result.warnings)
        # Upload status was checked for the newest open month (Feb 2026).
        call = uow.uploads.get_by_person_ids_with_transactions_in_date_range.call_args
        assert call.args[1] == date(2026, 2, 1)
        assert call.args[2] == date(2026, 2, 28)

    async def test_person_not_found_raises(self) -> None:
        uow = make_mock_uow()
        uow.persons.get_by_ids.return_value = []

        command = RecordWaivedSettlementCommand(
            from_person_id=ALICE.id,
            to_person_id=BOB.id,
        )
        with pytest.raises(NotFoundError):
            await RecordWaivedSettlementUseCase().execute(command, uow)


async def test_waive_allowed_on_finalized_month() -> None:
    """Lock Month freezes transactions, not payments: waiving the balance
    succeeds even when the covered month is locked."""
    tx = make_transaction(
        payer_person_id=ALICE.id,
        amount=Decimal("-100.00"),
        payer_percentage=50,
    )
    uow = _setup_uow(transactions=[tx])
    uow.reconciliation_periods.get_by_period.return_value = make_reconciliation_period(
        year=2026, month=1, is_finalized=True
    )

    command = RecordWaivedSettlementCommand(
        from_person_id=BOB.id,
        to_person_id=ALICE.id,
    )
    result = await RecordWaivedSettlementUseCase().execute(command, uow)
    assert result.settlement.is_waived is True
    uow.settlements.save.assert_called_once()


class TestYearScopedWaive:
    """``waive_year`` waives one calendar year; omitting it keeps the
    all-time behaviour the chat tool relies on."""

    @staticmethod
    def _debt(year: int, month: int, payer: Person, amount: str):
        return make_transaction(
            date=date(year, month, 15),
            payer_person_id=payer.id,
            amount=Decimal(amount),
            payer_percentage=50,
        )

    async def test_waives_only_the_requested_year(self) -> None:
        payment = make_settlement(
            amount=Decimal("50.00"),
            from_person_id=BOB.id,
            to_person_id=ALICE.id,
            settled_at=datetime(2026, 1, 4, tzinfo=UTC),
        )
        uow = _setup_uow(
            transactions=[
                self._debt(2025, 12, ALICE, "-100.00"),
                self._debt(2026, 3, ALICE, "-400.00"),
            ],
            settlements=[payment],
            # The January payment's portion covers December — old year.
            portions=[
                make_settlement_portion(
                    settlement_id=payment.id,
                    year=2025,
                    month=12,
                    amount=Decimal("50.00"),
                )
            ],
        )

        command = RecordWaivedSettlementCommand(
            from_person_id=BOB.id, to_person_id=ALICE.id, waive_year=2026
        )
        result = await RecordWaivedSettlementUseCase().execute(command, uow)

        assert result.settlement.amount == Decimal("200.00")
        assert result.settlement.is_waived is True
        portions = uow.settlement_portions.save_batch.call_args.args[0]
        assert [(p.year, p.month, p.amount) for p in portions] == [
            (2026, 3, Decimal("200.00"))
        ]

    async def test_waives_its_year_even_while_an_older_year_is_open(self) -> None:
        """Portions pin a waiver to its year — an open older year no longer
        blocks it (the FIFO-era refusal is gone)."""
        uow = _setup_uow(
            transactions=[
                self._debt(2025, 12, ALICE, "-100.00"),
                self._debt(2026, 3, ALICE, "-400.00"),
            ],
        )

        command = RecordWaivedSettlementCommand(
            from_person_id=BOB.id, to_person_id=ALICE.id, waive_year=2026
        )
        result = await RecordWaivedSettlementUseCase().execute(command, uow)
        assert result.settlement.amount == Decimal("200.00")
        portions = uow.settlement_portions.save_batch.call_args.args[0]
        assert [(p.year, p.month) for p in portions] == [(2026, 3)]

    async def test_rejects_a_year_with_nothing_outstanding(self) -> None:
        payment = make_settlement(
            amount=Decimal("200.00"),
            from_person_id=BOB.id,
            to_person_id=ALICE.id,
            settled_at=datetime(2026, 4, 1, tzinfo=UTC),
        )
        uow = _setup_uow(
            transactions=[self._debt(2026, 3, ALICE, "-400.00")],
            settlements=[payment],
            portions=[
                make_settlement_portion(
                    settlement_id=payment.id,
                    year=2026,
                    month=3,
                    amount=Decimal("200.00"),
                )
            ],
        )

        command = RecordWaivedSettlementCommand(
            from_person_id=BOB.id, to_person_id=ALICE.id, waive_year=2026
        )
        with pytest.raises(ValidationError, match="2026 is already settled"):
            await RecordWaivedSettlementUseCase().execute(command, uow)

    async def test_rejects_a_direction_the_year_does_not_owe(self) -> None:
        uow = _setup_uow(transactions=[self._debt(2026, 3, ALICE, "-400.00")])

        command = RecordWaivedSettlementCommand(
            from_person_id=ALICE.id, to_person_id=BOB.id, waive_year=2026
        )
        with pytest.raises(ValidationError, match="does not match"):
            await RecordWaivedSettlementUseCase().execute(command, uow)
