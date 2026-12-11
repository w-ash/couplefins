"""A confirmed chat write runs the commit its proposal stored, and the use case
re-checks the state at confirm time."""

from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import UUID

import pytest

from src.application.chat.pending_actions import PendingAction, pending_action_store
from src.application.chat.registry import execute_confirmed_action, execute_tool
from src.domain.exceptions import NotFoundError, PeriodFinalizedError, ValidationError
from tests.fixtures.factories import (
    ALICE,
    BOB,
    make_category,
    make_category_group,
    make_reconciliation_period,
    make_settlement,
    make_settlement_transaction_link,
    make_transaction,
)
from tests.fixtures.fake_llm_client import make_tool_context

_CTX = make_tool_context(ALICE, [ALICE, BOB])


async def _propose(tool: str, tool_input: dict[str, object]) -> PendingAction:
    proposal = await execute_tool(tool, tool_input, _CTX)
    return pending_action_store.claim(UUID(str(proposal["action_id"])), ALICE.id)


async def test_confirmed_budget_update_rejected_when_month_finalized(
    uow: AsyncMock,
) -> None:
    """The partner finalized the month between propose and confirm."""
    group = make_category_group()
    uow.category_groups.get_all.return_value = [group]
    uow.category_groups.get_by_id.return_value = group
    action = await _propose(
        "update_budget",
        {"group_name": group.name, "amount": 700, "year": 2026, "month": 4},
    )
    uow.reconciliation_periods.get_by_periods.return_value = [
        make_reconciliation_period(year=2026, month=4, is_finalized=True)
    ]

    with pytest.raises(PeriodFinalizedError):
        await execute_confirmed_action(action)

    uow.category_group_budgets.save.assert_not_called()


async def test_bulk_runs_tags_and_fields_in_one_uow(uow: AsyncMock) -> None:
    tx = make_transaction(tags=("shared",), category="Dining Out")
    uow.transactions.get_by_ids.return_value = [tx]
    action = await _propose(
        "bulk_update_transactions",
        {
            "transaction_ids": [str(tx.id)],
            "changes": {
                "tags": {"action": "add", "values": ["discuss"]},
                "is_excluded": True,
            },
        },
    )

    result, entity = await execute_confirmed_action(action)

    assert (result["updated_count"], entity) == (2, "transactions")
    uow.commit.assert_called_once()


async def test_bulk_rolls_back_the_tags_when_the_category_is_gone(
    uow: AsyncMock,
) -> None:
    """The category went between propose and confirm: the tag change staged
    in the same unit of work is never committed."""
    tx = make_transaction(tags=("shared",), category="Dining Out")
    uow.transactions.get_by_ids.return_value = [tx]
    uow.categories.get_by_name.return_value = make_category(name="Pets")
    action = await _propose(
        "bulk_update_transactions",
        {
            "transaction_ids": [str(tx.id)],
            "changes": {
                "tags": {"action": "add", "values": ["discuss"]},
                "category": "Pets",
            },
        },
    )
    uow.categories.get_by_name.return_value = None

    with pytest.raises(ValidationError, match="Unknown category"):
        await execute_confirmed_action(action)

    uow.transaction_edits.save_batch.assert_called_once()
    uow.commit.assert_not_called()


async def test_bulk_passes_joint_changes_by_id(uow: AsyncMock) -> None:
    """US-JOINT-1/2: names resolved at propose time reach the use case as ids."""
    deposit = make_transaction(joint=True, amount=Decimal("1600.00"))
    uow.transactions.get_by_ids.return_value = [deposit]
    action = await _propose(
        "bulk_update_transactions",
        {
            "transaction_ids": [str(deposit.id)],
            "changes": {"depositor": "Bob", "owner_shares": {"Alice": 30, "Bob": 70}},
        },
    )

    await execute_confirmed_action(action)

    updated = uow.transactions.update_mutable_fields.call_args.args[0]
    assert updated.depositor_person_id == BOB.id
    assert updated.owner_shares == {ALICE.id: 30, BOB.id: 70}
    uow.commit.assert_called_once()


async def test_finalize_locks_an_open_period(uow: AsyncMock) -> None:
    uow.reconciliation_periods.save.return_value = make_reconciliation_period(
        year=2026, month=3, is_finalized=True
    )
    action = await _propose("finalize_period", {"year": 2026, "month": 3})

    result, entity = await execute_confirmed_action(action)

    assert (result["status"], entity) == ("confirmed", "reconciliation")
    uow.reconciliation_periods.save.assert_called_once()
    uow.commit.assert_called_once()


async def test_finalize_rejects_a_period_finalized_meanwhile(uow: AsyncMock) -> None:
    action = await _propose("finalize_period", {"year": 2026, "month": 3})
    uow.reconciliation_periods.get_by_period.return_value = make_reconciliation_period(
        year=2026, month=3, is_finalized=True
    )

    with pytest.raises(ValidationError, match="already finalized"):
        await execute_confirmed_action(action)

    uow.reconciliation_periods.save.assert_not_called()


async def test_delete_settlement_rejects_a_settlement_gone_meanwhile(
    uow: AsyncMock,
) -> None:
    settlement = make_settlement()
    uow.settlements.get_by_id.return_value = settlement
    uow.settlement_transaction_links.get_by_settlement_ids.return_value = []
    action = await _propose("delete_settlement", {"settlement_id": str(settlement.id)})
    uow.settlements.get_by_id.return_value = None

    with pytest.raises(NotFoundError):
        await execute_confirmed_action(action)

    uow.settlements.delete.assert_not_called()


async def test_unlink_reports_a_link_gone_meanwhile(uow: AsyncMock) -> None:
    tx = make_transaction()
    settlement = make_settlement()
    uow.settlements.get_by_id.return_value = settlement
    uow.transactions.get_by_id.return_value = tx
    uow.settlement_transaction_links.get_by_transaction_id.return_value = [
        make_settlement_transaction_link(
            settlement_id=settlement.id, transaction_id=tx.id
        )
    ]
    uow.settlement_transaction_links.delete_by_settlement_and_transaction.return_value = 0
    action = await _propose(
        "unlink_settlement_transaction",
        {"settlement_id": str(settlement.id), "transaction_id": str(tx.id)},
    )

    with pytest.raises(ValidationError, match="no longer linked"):
        await execute_confirmed_action(action)


async def test_map_categories_passes_raw_category_names(uow: AsyncMock) -> None:
    """The card marks names as user data; the use case gets them raw."""
    group = make_category_group()
    uow.category_groups.get_all.return_value = [group]
    uow.category_groups.get_by_ids.return_value = [group]
    action = await _propose(
        "map_categories", {"mappings": [{"category": "Pets", "group_name": group.name}]}
    )

    result, entity = await execute_confirmed_action(action)

    assert (result["updated_count"], entity) == (1, "reconciliation")
    saved = uow.categories.save_batch.call_args.args[0]
    assert saved[0].name == "Pets"


async def test_split_batch_updates_every_entry(uow: AsyncMock) -> None:
    tx_a = make_transaction(payer_percentage=50)
    tx_b = make_transaction(payer_percentage=50)
    uow.transactions.get_by_ids.return_value = [tx_a, tx_b]
    action = await _propose(
        "update_transaction_split",
        {
            "splits": [
                {"transaction_id": str(tx_a.id), "payer_percentage": 60},
                {"transaction_id": str(tx_b.id), "payer_percentage": 60},
            ]
        },
    )

    result, _entity = await execute_confirmed_action(action)

    assert result["updated_count"] == 2


async def test_rename_group_keeps_the_transfer_kind(uow: AsyncMock) -> None:
    """A rename must keep the group's kind, or Transfer would become spending."""
    group = make_category_group(name="Transfer", kind="transfer")
    uow.category_groups.get_all.return_value = [group]
    uow.category_groups.get_by_id.return_value = group
    action = await _propose(
        "manage_category_group",
        {"action": "rename", "name": "Transfer", "new_name": "Transfers"},
    )

    await execute_confirmed_action(action)

    saved = uow.category_groups.save.call_args.args[0]
    assert (saved.name, saved.kind) == ("Transfers", "transfer")


async def test_add_settlement_merchant_reports_its_id(uow: AsyncMock) -> None:
    uow.settlement_merchants.save.side_effect = lambda merchant: merchant
    action = await _propose(
        "manage_settlement_merchant",
        {"action": "add", "name": "Venmo", "pattern": "venmo"},
    )

    result, entity = await execute_confirmed_action(action)

    assert entity == "settlements"
    saved = uow.settlement_merchants.save.call_args.args[0]
    assert (saved.name, result["merchant_id"]) == ("Venmo", str(saved.id))
