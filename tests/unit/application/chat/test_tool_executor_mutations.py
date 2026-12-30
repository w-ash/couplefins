"""Chat write tools propose: each stores a pending action and returns a
pending_confirmation reply, and never runs the write itself."""

from datetime import date
from decimal import Decimal
from unittest.mock import AsyncMock
import uuid

import pytest

from src.application.chat.registry import execute_tool
from src.application.use_cases.settle_up import GetSettleUpDataResult
from src.application.use_cases.transactions import SearchTransactionsResult
from src.domain.exceptions import (
    DomainError,
    NotFoundError,
    PeriodFinalizedError,
    ToolExecutionError,
    ValidationError,
)
from src.domain.ledger import SettlementLedger
from src.domain.reconciliation import SettlementResult
from tests.fixtures.factories import (
    ALICE,
    BOB,
    make_category,
    make_category_group,
    make_category_group_budget,
    make_reconciliation_period,
    make_settlement_merchant,
    make_transaction,
)
from tests.fixtures.fake_llm_client import make_tool_context
from tests.unit.application.chat.conftest import Stub

CTX = make_tool_context(ALICE, [ALICE, BOB])
FOOD = make_category_group(name="Food & Dining")


@pytest.fixture
def food(uow: AsyncMock) -> AsyncMock:
    """A unit of work whose one category group is Food & Dining."""
    uow.category_groups.get_all.return_value = [FOOD]
    return uow


def _settle_data(
    *, is_finalized: bool = False, warnings: list[str] | None = None
) -> GetSettleUpDataResult:
    return GetSettleUpDataResult(
        year=2026,
        month=3,
        years=[],
        months=[],
        settlements=[],
        upload_statuses=[],
        persons=[ALICE, BOB],
        is_finalized=is_finalized,
        finalized_at=None,
        transaction_count=82,
        latest_transaction_month=(2026, 3),
        finalization_warnings=warnings or [],
        payer_splits=[],
        payer_group_splits=[],
    )


def _ledger(outstanding: SettlementResult | None) -> SettlementLedger:
    span = ((2026, 2), (2026, 3)) if outstanding else None
    return SettlementLedger(
        outstanding=outstanding, span=span, months=(), years=(), settlements=()
    )


# --- update_budget ---


async def test_update_budget_returns_pending_confirmation(food: AsyncMock) -> None:
    result = await execute_tool(
        "update_budget",
        {"group_name": "Food & Dining", "amount": 700, "year": 2026, "month": 4},
        CTX,
    )

    assert result["status"] == "pending_confirmation"
    assert "action_id" in result
    assert "Food & Dining" in str(result["description"])
    assert "$700.00" in str(result["description"])
    assert result["details"] == {
        "group_name": "Food & Dining",
        "amount": 700,
        "year": 2026,
        "month": 4,
        "scope": "household",
    }
    food.category_group_budgets.save.assert_not_called()


async def test_update_budget_unknown_group_raises(food: AsyncMock) -> None:
    with pytest.raises(ToolExecutionError, match="Unknown category group"):
        await execute_tool(
            "update_budget",
            {"group_name": "Nonexistent", "amount": 100, "year": 2026, "month": 4},
            CTX,
        )


async def test_update_budget_in_a_finalized_month_raises(food: AsyncMock) -> None:
    food.reconciliation_periods.get_by_periods.return_value = [
        make_reconciliation_period(year=2026, month=4, is_finalized=True)
    ]

    with pytest.raises(PeriodFinalizedError, match="April 2026 is finalized"):
        await execute_tool(
            "update_budget",
            {"group_name": "Food & Dining", "amount": 100, "year": 2026, "month": 4},
            CTX,
        )


# --- update_transaction_split ---


async def test_update_transaction_split_returns_pending(uow: AsyncMock) -> None:
    tx = make_transaction(
        merchant="Whole Foods", payer_percentage=50, payer_person_id=ALICE.id
    )
    uow.transactions.get_by_ids.return_value = [tx]

    result = await execute_tool(
        "update_transaction_split",
        {"splits": [{"transaction_id": str(tx.id), "payer_percentage": 70}]},
        CTX,
    )

    assert result["status"] == "pending_confirmation"
    details = result["details"]
    # A single split keeps its row's keys flat: the web card renders them.
    assert (details["merchant"], details["new_split"]) == ("Whole Foods", "70/30")
    assert details["count"] == 1
    assert "transaction_id" not in details


async def test_update_transaction_split_batch_returns_pending(uow: AsyncMock) -> None:
    tx_a = make_transaction(merchant="Rent Co", payer_person_id=ALICE.id)
    tx_b = make_transaction(merchant="Rent Co", payer_person_id=ALICE.id)
    uow.transactions.get_by_ids.return_value = [tx_a, tx_b]

    result = await execute_tool(
        "update_transaction_split",
        {
            "splits": [
                {"transaction_id": str(tx_a.id), "payer_percentage": 60},
                {"transaction_id": str(tx_b.id), "payer_percentage": 60},
            ]
        },
        CTX,
    )

    assert result["details"]["count"] == 2
    assert "2 transactions to 60/40" in str(result["description"])
    assert "merchant" not in result["details"]


@pytest.mark.parametrize(
    ("tool_input", "message"),
    [
        ({}, "Provide a splits array"),
        (
            {"splits": [{"transaction_id": "not-a-uuid", "payer_percentage": 50}]},
            "Invalid transaction ID: not-a-uuid",
        ),
    ],
)
async def test_update_transaction_split_rejects_bad_input(
    tool_input: dict[str, object], message: str
) -> None:
    with pytest.raises(ToolExecutionError, match=message):
        await execute_tool("update_transaction_split", tool_input, CTX)


async def test_split_proposal_rejects_a_joint_row(uow: AsyncMock) -> None:
    joint = make_transaction(joint=True)
    uow.transactions.get_by_ids.return_value = [joint]

    with pytest.raises(ValidationError, match="no payer split"):
        await execute_tool(
            "update_transaction_split",
            {"splits": [{"transaction_id": str(joint.id), "payer_percentage": 50}]},
            CTX,
        )


# --- bulk_update_transactions ---


async def test_bulk_update_exceeds_limit_raises() -> None:
    ids = [str(uuid.uuid4()) for _ in range(101)]
    with pytest.raises(ToolExecutionError, match="Maximum 100"):
        await execute_tool(
            "bulk_update_transactions",
            {"transaction_ids": ids, "changes": {"household": True}},
            CTX,
        )


async def test_bulk_update_returns_pending(uow: AsyncMock) -> None:
    tx = make_transaction(payer_person_id=ALICE.id)
    uow.transactions.get_by_ids.return_value = [tx]
    changes = {"household": True, "tags": {"action": "add", "values": ["discuss"]}}

    result = await execute_tool(
        "bulk_update_transactions",
        {"transaction_ids": [str(tx.id)], "changes": changes},
        CTX,
    )

    assert result["status"] == "pending_confirmation"
    assert result["details"] == {"count": 1, "changes": changes}
    assert "household=true" in str(result["description"])
    # Tag values are user data — wrapped inline in the model-facing prose.
    assert "add tags: <user_data>discuss</user_data>" in str(result["description"])
    uow.commit.assert_not_called()


async def test_bulk_update_spanning_finalized_month_rejected(uow: AsyncMock) -> None:
    """A batch touching a finalized month is rejected at propose time —
    even when other transactions in the batch are in open months."""
    tx_open = make_transaction(date=date(2026, 3, 10))
    tx_locked = make_transaction(date=date(2026, 2, 10))
    uow.transactions.get_by_ids.return_value = [tx_open, tx_locked]
    uow.reconciliation_periods.get_by_periods.return_value = [
        make_reconciliation_period(year=2026, month=2, is_finalized=True)
    ]

    with pytest.raises(PeriodFinalizedError, match="February 2026 is finalized"):
        await execute_tool(
            "bulk_update_transactions",
            {
                "transaction_ids": [str(tx_open.id), str(tx_locked.id)],
                "changes": {"household": True},
            },
            CTX,
        )


async def test_bulk_update_missing_transaction_rejected(uow: AsyncMock) -> None:
    """Every ID in the batch must exist — not just the first."""
    tx = make_transaction()
    missing_id = uuid.uuid4()
    uow.transactions.get_by_ids.return_value = [tx]

    with pytest.raises(NotFoundError, match=f"Transaction {missing_id} not found"):
        await execute_tool(
            "bulk_update_transactions",
            {
                "transaction_ids": [str(tx.id), str(missing_id)],
                "changes": {"household": True},
            },
            CTX,
        )


async def test_bulk_update_unknown_category_raises(uow: AsyncMock) -> None:
    tx = make_transaction()
    uow.transactions.get_by_ids.return_value = [tx]
    uow.categories.get_by_name.return_value = None

    with pytest.raises(ValidationError, match="Unknown category: Bogus"):
        await execute_tool(
            "bulk_update_transactions",
            {"transaction_ids": [str(tx.id)], "changes": {"category": "Bogus"}},
            CTX,
        )


async def test_bulk_update_payer_percentage_out_of_range_raises(
    uow: AsyncMock,
) -> None:
    tx = make_transaction()
    uow.transactions.get_by_ids.return_value = [tx]

    with pytest.raises(ValidationError, match="payer_percentage must be 0-100"):
        await execute_tool(
            "bulk_update_transactions",
            {"transaction_ids": [str(tx.id)], "changes": {"payer_percentage": 150}},
            CTX,
        )


@pytest.mark.parametrize(
    ("tags", "action", "refused"),
    [(("joint",), "remove", False), ((), "add", True)],
)
async def test_bulk_update_judges_a_split_by_the_tags_the_change_leaves(
    uow: AsyncMock, tags: tuple[str, ...], action: str, refused: bool
) -> None:
    tx = make_transaction(tags=tags, payer_percentage=100)
    uow.transactions.get_by_ids.return_value = [tx]
    request = {
        "transaction_ids": [str(tx.id)],
        "changes": {
            "payer_percentage": 50,
            "tags": {"action": action, "values": ["Joint"]},
        },
    }

    if refused:
        with pytest.raises(ValidationError, match="no payer split"):
            await execute_tool("bulk_update_transactions", request, CTX)
    else:
        result = await execute_tool("bulk_update_transactions", request, CTX)
        assert result["status"] == "pending_confirmation"


# --- bulk_update_transactions: joint rows (US-JOINT-1, US-JOINT-2) ---


async def test_bulk_update_resolves_joint_changes_by_name(uow: AsyncMock) -> None:
    deposit = make_transaction(joint=True, amount=Decimal("1600.00"))
    uow.transactions.get_by_ids.return_value = [deposit]
    changes = {"depositor": "alice", "owner_shares": {"Alice": 60, "Bob": 40}}

    result = await execute_tool(
        "bulk_update_transactions",
        {"transaction_ids": [str(deposit.id)], "changes": changes},
        CTX,
    )

    assert result["details"]["changes"] == changes
    assert "depositor to Alice" in str(result["description"])
    assert "owner shares Alice 60 / Bob 40" in str(result["description"])


async def test_bulk_update_clears_joint_changes(uow: AsyncMock) -> None:
    deposit = make_transaction(joint=True, amount=Decimal("1600.00"))
    uow.transactions.get_by_ids.return_value = [deposit]

    result = await execute_tool(
        "bulk_update_transactions",
        {
            "transaction_ids": [str(deposit.id)],
            "changes": {"depositor": "none", "owner_shares": {}},
        },
        CTX,
    )

    assert "depositor unassigned" in str(result["description"])
    assert "owner shares reset to 50/50" in str(result["description"])


@pytest.mark.parametrize(
    ("joint", "changes", "message"),
    [
        (True, {"owner_shares": {"Alice": 100}}, "name 2 owners"),
        (True, {"owner_shares": {"Alice": 60, "Bob": 30}}, "sum to 100"),
        (True, {"owner_shares": {"Alice": 60, "Carol": 40}}, "Unknown person: Carol"),
        (False, {"depositor": "Alice"}, "Only a joint-account row"),
        (True, {"payer_percentage": 50}, "no payer split"),
        (True, {"household": False}, "always household"),
    ],
)
async def test_bulk_update_rejects_changes_the_row_does_not_allow(
    uow: AsyncMock, joint: bool, changes: dict[str, object], message: str
) -> None:
    tx = make_transaction(joint=joint)
    uow.transactions.get_by_ids.return_value = [tx]

    with pytest.raises(DomainError, match=message):
        await execute_tool(
            "bulk_update_transactions",
            {"transaction_ids": [str(tx.id)], "changes": changes},
            CTX,
        )


# --- search_transactions ---


async def test_search_transactions_includes_id(stub: Stub) -> None:
    """Regression: search_transactions must return transaction IDs."""
    tx = make_transaction(merchant="Test Store", payer_person_id=ALICE.id)
    stub(
        "search_transactions",
        SearchTransactionsResult(transactions=[tx], total_count=1),
    )

    result = await execute_tool("search_transactions", {"year": 2026, "month": 3}, CTX)

    assert result["transactions"][0]["id"] == str(tx.id)


# --- budgets ---


async def test_delete_budget_returns_pending_with_current_amount(
    food: AsyncMock,
) -> None:
    food.category_group_budgets.get_all.return_value = [
        make_category_group_budget(
            group_id=FOOD.id, monthly_amount=Decimal("700.00"), year=2026, month=3
        )
    ]

    result = await execute_tool(
        "delete_budget",
        {"group_name": "Food & Dining", "year": 2026, "month": 3},
        CTX,
    )

    assert result["status"] == "pending_confirmation"
    assert "budget_id" not in result["details"]
    assert result["details"]["current_amount"] == pytest.approx(700.0)
    assert "$700.00" in str(result["description"])


async def test_delete_budget_missing_budget_raises(food: AsyncMock) -> None:
    with pytest.raises(ToolExecutionError, match="No household budget"):
        await execute_tool(
            "delete_budget",
            {"group_name": "Food & Dining", "year": 2026, "month": 3},
            CTX,
        )


async def test_copy_budgets_counts_skips(uow: AsyncMock) -> None:
    uow.category_group_budgets.get_all.return_value = [
        make_category_group_budget(group_id=FOOD.id, year=2026, month=3),
        make_category_group_budget(year=2026, month=3),
        # Target already has the Food & Dining budget → skipped.
        make_category_group_budget(group_id=FOOD.id, year=2026, month=4),
    ]

    result = await execute_tool(
        "copy_budgets",
        {"from_year": 2026, "from_month": 3, "to_year": 2026, "to_month": 4},
        CTX,
    )

    assert result["details"]["copy_count"] == 1
    assert result["details"]["skipped_count"] == 1


# --- categories ---


@pytest.mark.parametrize(
    ("tool", "tool_input"),
    [
        ("manage_category_group", {"action": "rename", "name": "X", "new_name": "Y"}),
        ("map_categories", {"mappings": [{"category": "Pets", "group_name": "X"}]}),
    ],
)
async def test_unknown_group_lists_valid_names(
    food: AsyncMock, tool: str, tool_input: dict[str, object]
) -> None:
    with pytest.raises(ToolExecutionError, match="Valid groups: Food & Dining"):
        await execute_tool(tool, tool_input, CTX)


async def test_manage_category_group_rejects_an_unknown_action(food: AsyncMock) -> None:
    with pytest.raises(ToolExecutionError, match="Unknown action: merge"):
        await execute_tool(
            "manage_category_group", {"action": "merge", "name": "Food & Dining"}, CTX
        )


async def test_manage_category_group_delete_surfaces_category_fate(
    food: AsyncMock,
) -> None:
    lifestyle = make_category_group(name="Lifestyle")
    food.category_groups.get_all.return_value = [FOOD, lifestyle]
    food.categories.get_all.return_value = [
        make_category(name="Groceries", group_id=FOOD.id),
        make_category(name="Dining Out", group_id=FOOD.id),
    ]

    result = await execute_tool(
        "manage_category_group",
        {
            "action": "delete",
            "name": "Food & Dining",
            "move_categories_to": "Lifestyle",
        },
        CTX,
    )

    assert result["details"]["category_count"] == 2
    assert result["details"]["move_categories_to"] == "Lifestyle"
    assert "move to Lifestyle" in str(result["description"])


async def test_map_categories_resolves_group_names(food: AsyncMock) -> None:
    result = await execute_tool(
        "map_categories",
        {"mappings": [{"category": "Pets", "group_name": "food & dining"}]},
        CTX,
    )

    assert result["details"]["mappings"] == [
        {"category": "Pets", "group_name": "Food & Dining"}
    ]


# --- periods ---


async def test_finalize_period_already_finalized_raises(stub: Stub) -> None:
    stub("get_settle_up_data", _settle_data(is_finalized=True))

    with pytest.raises(ToolExecutionError, match="already finalized"):
        await execute_tool("finalize_period", {"year": 2026, "month": 3}, CTX)


async def test_finalize_period_surfaces_advisory_warnings(stub: Stub) -> None:
    stub("get_settle_up_data", _settle_data(warnings=["No upload from Bob"]))

    result = await execute_tool("finalize_period", {"year": 2026, "month": 3}, CTX)

    assert result["status"] == "pending_confirmation"
    assert result["details"]["warnings"] == ["No upload from Bob"]
    assert result["details"]["transaction_count"] == 82


async def test_unfinalize_period_not_finalized_raises(uow: AsyncMock) -> None:
    with pytest.raises(ToolExecutionError, match="not finalized"):
        await execute_tool("unfinalize_period", {"year": 2026, "month": 3}, CTX)


# --- settlements ---


async def test_record_settlement_unknown_person_lists_couple() -> None:
    with pytest.raises(ToolExecutionError, match="The couple is: Alice, Bob"):
        await execute_tool(
            "record_settlement",
            {"from_person": "Carol", "to_person": "Bob", "amount": 100},
            CTX,
        )


async def test_record_settlement_returns_pending_with_covered_months() -> None:
    result = await execute_tool(
        "record_settlement",
        {
            "from_person": "alice",
            "to_person": "Bob",
            "amount": 147.5,
            "method": "Venmo",
            "covered_months": ["2026-03"],
        },
        CTX,
    )

    assert result["status"] == "pending_confirmation"
    details = result["details"]
    assert (details["from"], details["to"]) == ("Alice", "Bob")
    assert details["covered_months"] == [{"year": 2026, "month": 3}]
    assert "$147.50 from Alice to Bob via Venmo" in str(result["description"])
    assert "covering March 2026" in str(result["description"])


async def test_record_settlement_linked_legs_correct_direction(uow: AsyncMock) -> None:
    """The card shows the legs' true sender and recipient, not the model's
    stated direction — the user confirms what actually happened."""
    sent = make_transaction(payer_person_id=ALICE.id, amount=Decimal("-1500.00"))
    received = make_transaction(payer_person_id=BOB.id, amount=Decimal("1500.00"))
    uow.transactions.get_by_ids.return_value = [sent, received]

    result = await execute_tool(
        "record_settlement",
        {
            "from_person": "Bob",
            "to_person": "Alice",
            "amount": 1500,
            "linked_transaction_ids": [str(sent.id), str(received.id)],
        },
        CTX,
    )

    details = result["details"]
    assert (details["from"], details["to"]) == ("Alice", "Bob")
    assert details["linked_transaction_count"] == 2
    assert "from Alice to Bob" in str(result["description"])


async def test_waive_settlement_nothing_outstanding_raises(stub: Stub) -> None:
    stub("_load_ledger", _ledger(None))

    with pytest.raises(ToolExecutionError, match="nothing to waive"):
        await execute_tool("waive_settlement", {}, CTX)


async def test_waive_settlement_captures_direction(stub: Stub) -> None:
    owed = SettlementResult(
        amount=Decimal("321.00"), from_person_id=BOB.id, to_person_id=ALICE.id
    )
    stub("_load_ledger", _ledger(owed))

    result = await execute_tool("waive_settlement", {}, CTX)

    details = result["details"]
    assert (details["from"], details["to"]) == ("Bob", "Alice")
    assert details["covers"] == "2026-02 to 2026-03"
    assert "Bob owes Alice" in str(result["description"])


@pytest.mark.parametrize(
    ("tool_input", "message"),
    [
        # DB-sourced merchant names are wrapped in model-facing error text.
        (
            {"action": "remove", "name": "Wise"},
            "Configured: <user_data>Venmo</user_data>",
        ),
        ({"action": "add", "name": "venmo", "pattern": "venmo"}, "already exists"),
        ({"action": "rename", "name": "Venmo"}, "Unknown action: rename"),
    ],
)
async def test_manage_settlement_merchant_rejects(
    uow: AsyncMock, tool_input: dict[str, object], message: str
) -> None:
    uow.settlement_merchants.get_all.return_value = [
        make_settlement_merchant(name="Venmo")
    ]

    with pytest.raises(ToolExecutionError, match=message):
        await execute_tool("manage_settlement_merchant", tool_input, CTX)
