from datetime import date

import pytest

from src.application.use_cases.settlements import unlink_settlement_transaction
from src.domain.exceptions import NotFoundError, PeriodFinalizedError
from tests.fixtures.factories import (
    make_reconciliation_period,
    make_settlement,
    make_settlement_transaction_link,
    make_transaction,
)
from tests.fixtures.mocks import make_mock_uow


class TestUnlinkSettlementTransaction:
    async def test_unlinks_and_clears_is_settlement(self) -> None:
        settlement = make_settlement()
        tx = make_transaction(is_settlement=True)
        uow = make_mock_uow()
        uow.settlements.get_by_id.return_value = settlement
        uow.transactions.get_by_id.return_value = tx
        uow.settlement_transaction_links.delete_by_settlement_and_transaction.return_value = 1
        uow.settlement_transaction_links.get_by_transaction_id.return_value = []
        uow.transactions.update_mutable_fields.return_value = tx
        await unlink_settlement_transaction(
            uow, settlement_id=settlement.id, transaction_id=tx.id
        )

        uow.transactions.update_mutable_fields.assert_called_once()
        updated_tx = uow.transactions.update_mutable_fields.call_args.args[0]
        assert updated_tx.is_settlement is False

    async def test_an_unlinked_row_tagged_joint_is_an_advance_again(self) -> None:
        settlement = make_settlement()
        tx = make_transaction(is_settlement=True, household=False, tags=("joint",))
        uow = make_mock_uow()
        uow.settlements.get_by_id.return_value = settlement
        uow.transactions.get_by_id.return_value = tx
        uow.settlement_transaction_links.delete_by_settlement_and_transaction.return_value = 1
        uow.settlement_transaction_links.get_by_transaction_id.return_value = []
        await unlink_settlement_transaction(
            uow, settlement_id=settlement.id, transaction_id=tx.id
        )

        saved = uow.transactions.update_mutable_fields.call_args.args[0]
        assert (saved.is_settlement, saved.household, saved.payer_percentage) == (
            False,
            True,
            100,
        )

    async def test_keeps_is_settlement_when_other_links_remain(self) -> None:
        settlement = make_settlement()
        tx = make_transaction(is_settlement=True)
        remaining_link = make_settlement_transaction_link(transaction_id=tx.id)
        uow = make_mock_uow()
        uow.settlements.get_by_id.return_value = settlement
        uow.transactions.get_by_id.return_value = tx
        uow.settlement_transaction_links.delete_by_settlement_and_transaction.return_value = 1
        uow.settlement_transaction_links.get_by_transaction_id.return_value = [
            remaining_link
        ]
        await unlink_settlement_transaction(
            uow, settlement_id=settlement.id, transaction_id=tx.id
        )

        uow.transactions.update_mutable_fields.assert_not_called()

    async def test_a_row_not_linked_raises_not_found(self) -> None:
        settlement = make_settlement()
        tx = make_transaction(is_settlement=True)
        uow = make_mock_uow()
        uow.settlements.get_by_id.return_value = settlement
        uow.transactions.get_by_id.return_value = tx
        uow.settlement_transaction_links.delete_by_settlement_and_transaction.return_value = 0
        with pytest.raises(NotFoundError, match="not linked"):
            await unlink_settlement_transaction(
                uow, settlement_id=settlement.id, transaction_id=tx.id
            )
        uow.transactions.update_mutable_fields.assert_not_called()
        uow.commit.assert_not_called()

    async def test_settlement_not_found_raises(self) -> None:
        uow = make_mock_uow()
        uow.settlements.get_by_id.return_value = None
        with pytest.raises(NotFoundError):
            await unlink_settlement_transaction(
                uow,
                settlement_id=make_settlement().id,
                transaction_id=make_transaction().id,
            )

    async def test_transaction_not_found_raises(self) -> None:
        settlement = make_settlement()
        uow = make_mock_uow()
        uow.settlements.get_by_id.return_value = settlement
        uow.transactions.get_by_id.return_value = None
        with pytest.raises(NotFoundError):
            await unlink_settlement_transaction(
                uow, settlement_id=settlement.id, transaction_id=make_transaction().id
            )


async def test_finalized_period_raises() -> None:
    settlement = make_settlement()
    tx = make_transaction(date=date(2026, 1, 20), is_settlement=True)
    uow = make_mock_uow()
    uow.settlements.get_by_id.return_value = settlement
    uow.transactions.get_by_id.return_value = tx
    uow.reconciliation_periods.get_by_periods.return_value = [
        make_reconciliation_period(year=2026, month=1, is_finalized=True)
    ]
    with pytest.raises(PeriodFinalizedError):
        await unlink_settlement_transaction(
            uow, settlement_id=settlement.id, transaction_id=tx.id
        )
    uow.settlement_transaction_links.delete_by_settlement_and_transaction.assert_not_called()
