"""Tests for the chat tool executor.

Strategy: mock execute_use_case so each tool handler runs against
controlled return values without needing a real database.
"""

from datetime import UTC, date, datetime
from decimal import Decimal
import uuid

from attrs import evolve
import pytest

from src.application.chat.registry import execute_tool
from src.application.chat.tool_executor import handle_search_transactions
from src.application.use_cases._shared.house_example import example_house
from src.application.use_cases._shared.settlement_math import LedgerSettlementRecord
from src.application.use_cases._shared.settlement_records import SettlementRecord
from src.application.use_cases._shared.transaction_reads import TagFilter
from src.application.use_cases._shared.upload_status import UploadStatus
from src.application.use_cases.accounts import ListedAccount
from src.application.use_cases.adjustments import PreviewAdjustmentsResult
from src.application.use_cases.budgets import GetBudgetOverviewResult
from src.application.use_cases.categories import CategoryGroupWithCategories
from src.application.use_cases.dashboard import (
    GetDashboardResult,
    MonthHistoryEntry,
)
from src.application.use_cases.house import HOUSE_SECTIONS, GetHouseResult
from src.application.use_cases.insights import GetSpendingTrendsResult
from src.application.use_cases.reconciliation import GetReconciliationResult
from src.application.use_cases.settle_up import GetSettleUpDataResult
from src.application.use_cases.transactions import (
    GetTransactionEditsResult,
    SearchTransactionsResult,
)
from src.application.use_cases.uploads import UploadHistoryEntry
from src.domain.budget import BudgetOverview, CategoryGroupBudgetStatus
from src.domain.categories import CategoryGroupBreakdown
from src.domain.entities.import_event import ImportEvent
from src.domain.exceptions import ToolExecutionError, ValidationError
from src.domain.export.adjustments import Adjustment
from src.domain.insights import SpendingFlow, SpendingTrends
from src.domain.ledger import (
    LedgerMonth,
    LedgerSettlement,
    LedgerYear,
    PortionPlan,
    SettlementLedger,
    empty_ledger_year,
)
from src.domain.reconciliation import (
    PersonSummary,
    ReconciliationSummary,
    SettlementResult,
)
from src.domain.settlement_matching import SettlementCandidate
from tests.fixtures.factories import (
    ALICE,
    BOB,
    make_account,
    make_category,
    make_category_group,
    make_category_group_budget,
    make_co_owned_asset,
    make_joint_account,
    make_settlement,
    make_settlement_merchant,
    make_transaction,
    make_transaction_edit,
)
from tests.fixtures.fake_llm_client import make_tool_context
from tests.unit.application.chat.conftest import Stub

PERSONS = [ALICE, BOB]
CTX = make_tool_context(ALICE, PERSONS)


def _settle_result(
    *, owed_amount: Decimal = Decimal("147.50"), finalized: bool = False
) -> GetSettleUpDataResult:
    owed = SettlementResult(
        amount=owed_amount,
        from_person_id=ALICE.id,
        to_person_id=BOB.id,
    )
    return GetSettleUpDataResult(
        year=2026,
        month=3,
        years=[
            LedgerYear(
                year=2026,
                charged=owed,
                paid=None,
                balance=owed,
                span=((2026, 3), (2026, 3)),
            )
        ],
        months=[
            LedgerMonth(
                year=2026,
                month=3,
                charged=owed,
                paid=None,
                balance=owed,
                status="unpaid",
                runs_against_year=False,
            )
        ],
        settlements=[],
        upload_statuses=[
            UploadStatus(
                person_id=ALICE.id,
                person_name="Alice",
                has_uploaded=True,
                upload_count=47,
            ),
            UploadStatus(
                person_id=BOB.id, person_name="Bob", has_uploaded=True, upload_count=35
            ),
        ],
        persons=PERSONS,
        is_finalized=finalized,
        finalized_at=None,
        transaction_count=82,
        latest_transaction_month=(2026, 3),
        finalization_warnings=[],
        payer_splits=[],
        payer_group_splits=[],
    )


async def test_settlement_balance_happy_path(stub: Stub) -> None:
    stub("get_settle_up_data", _settle_result())
    result = await execute_tool(
        "get_settlement_balance",
        {"year": 2026, "month": 3},
        CTX,
    )

    assert result["charged"] == {
        "amount": pytest.approx(147.50),
        "from": "Alice",
        "to": "Bob",
    }
    assert result["balance"] == {
        "amount": pytest.approx(147.50),
        "from": "Alice",
        "to": "Bob",
    }
    assert result["is_finalized"] is False
    assert len(result["uploads"]) == 2
    assert result["status"] == "unpaid"
    assert result["paid"] is None
    assert result["year_balance"] == result["balance"]


async def test_settlement_balance_swung_month_names_reversed_debtor(stub: Stub) -> None:
    # Gross: Alice owes Bob $50; Alice paid $60 → balance: Bob owes Alice $10.

    base = _settle_result(owed_amount=Decimal("50.00"))
    swung_balance = SettlementResult(
        amount=Decimal("10.00"),
        from_person_id=BOB.id,
        to_person_id=ALICE.id,
    )
    swung = evolve(
        base,
        months=[
            evolve(
                base.months[0],
                balance=swung_balance,
                status="partially_settled",
            )
        ],
    )

    stub("get_settle_up_data", swung)
    result = await execute_tool(
        "get_settlement_balance",
        {"year": 2026, "month": 3},
        CTX,
    )

    assert result["charged"]["from"] == "Alice"
    assert result["balance"] == {
        "amount": pytest.approx(10.0),
        "from": "Bob",
        "to": "Alice",
    }


async def test_settlement_balance_without_month_returns_outstanding(stub: Stub) -> None:

    ledger = SettlementLedger(
        outstanding=SettlementResult(
            amount=Decimal("842.00"),
            from_person_id=ALICE.id,
            to_person_id=BOB.id,
        ),
        span=((2026, 3), (2026, 5)),
        months=(),
        years=(),
        settlements=(),
    )

    # _outstanding_balance_summary's inner loader returns the ledger directly.
    stub("_load_ledger", ledger)
    result = await execute_tool("get_settlement_balance", {}, CTX)

    assert result["scope"] == "all_months"
    assert result["outstanding"] == {
        "amount": pytest.approx(842.0),
        "from": "Alice",
        "to": "Bob",
    }
    assert result["outstanding_span"] == {"start": "2026-03", "end": "2026-05"}
    assert result["remaining_balance"] == pytest.approx(842.0)
    assert result["net_from"] == "Alice"
    assert result["net_to"] == "Bob"


async def test_settlement_balance_without_month_all_settled(stub: Stub) -> None:

    ledger = SettlementLedger(
        outstanding=None,
        span=None,
        months=(),
        years=(),
        settlements=(),
    )

    stub("_load_ledger", ledger)
    result = await execute_tool("get_settlement_balance", {}, CTX)

    assert result["outstanding"] is None
    assert result["outstanding_span"] is None
    assert result["remaining_balance"] == pytest.approx(0.0)
    assert "settled" in str(result["status"])


@pytest.mark.parametrize("tool_input", [{"year": 2026}, {"month": 3}])
async def test_settlement_balance_partial_period_raises(
    tool_input: dict[str, object],
) -> None:
    """Only one of year/month is an ambiguous request — reject it."""
    with pytest.raises(
        ToolExecutionError, match="year and month must be provided together"
    ):
        await execute_tool("get_settlement_balance", tool_input, CTX)


async def test_settlement_balance_no_charges(stub: Stub) -> None:

    result_no_charges = evolve(_settle_result(), months=[], years=[])

    stub("get_settle_up_data", result_no_charges)
    result = await execute_tool(
        "get_settlement_balance",
        {"year": 2026, "month": 3},
        CTX,
    )

    assert result["charged"] is None
    assert result["balance"] is None
    assert result["note"] == "No settlement-relevant charges this month"


async def test_dashboard_status_happy_path(stub: Stub) -> None:
    stub("get_settle_up_data", _settle_result())
    result = await execute_tool(
        "get_dashboard_status",
        {"year": 2026, "month": 3},
        CTX,
    )

    assert result["is_finalized"] is False
    assert result["transaction_count"] == 82
    assert result["uploads"][0]["person"] == "Alice"
    assert result["uploads"][0]["uploaded"] is True
    assert result["finalization_warnings"] == []


async def test_dashboard_status_includes_warnings(stub: Stub) -> None:

    result_with_warnings = evolve(
        _settle_result(), finalization_warnings=["3 unmapped categories"]
    )

    stub("get_settle_up_data", result_with_warnings)
    result = await execute_tool(
        "get_dashboard_status",
        {"year": 2026, "month": 3},
        CTX,
    )

    assert result["finalization_warnings"] == ["3 unmapped categories"]


async def test_unknown_tool_raises() -> None:
    with pytest.raises(ToolExecutionError, match="Unknown tool"):
        await execute_tool("nonexistent_tool", {}, CTX)


async def test_tool_execution_error_wraps_exception(stub: Stub) -> None:
    stub("get_settle_up_data", None).side_effect = ValueError("something broke")
    with pytest.raises(ToolExecutionError, match="something broke"):
        await execute_tool(
            "get_settlement_balance",
            {"year": 2026, "month": 3},
            CTX,
        )


async def test_budget_overview_happy_path(stub: Stub) -> None:
    overview = BudgetOverview(
        year=2026,
        month=3,
        group_statuses=[
            CategoryGroupBudgetStatus(
                group_id=uuid.uuid4(),
                group_name="Food & Dining",
                budget_id=uuid.uuid4(),
                monthly_budget=Decimal("800.00"),
                monthly_spent=Decimal("742.00"),
                ytd_budget=Decimal("2400.00"),
                ytd_spent=Decimal("2100.00"),
                monthly_health="near_limit",
                ytd_health="on_track",
                average_monthly_spending=Decimal("700.00"),
                categories=[],
                budgeted_months=3,
            ),
        ],
        total_monthly_budget=Decimal("800.00"),
        total_monthly_spent=Decimal("742.00"),
        total_ytd_budget=Decimal("2400.00"),
        total_ytd_spent=Decimal("2100.00"),
    )
    budget_result = GetBudgetOverviewResult(
        overview=overview,
        budgets=[],
        categories=[],
        persons=PERSONS,
    )

    stub("get_budget_overview", budget_result)
    result = await execute_tool(
        "get_budget_overview",
        {"year": 2026, "month": 3},
        CTX,
    )

    assert result["month"] == "2026-03"
    assert len(result["groups"]) == 1
    assert result["groups"][0]["name"] == "Food & Dining"
    assert result["groups"][0]["spent"] == pytest.approx(742.0)
    assert result["groups"][0]["budget"] == pytest.approx(800.0)
    assert result["total_spent"] == pytest.approx(742.0)


async def test_search_transactions_happy_path(stub: Stub) -> None:
    txns = [
        make_transaction(
            merchant="Whole Foods",
            amount=Decimal("-83.42"),
            category="Groceries",
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
    ]

    search_result = SearchTransactionsResult(
        transactions=txns,
        total_count=1,
    )

    stub("search_transactions", search_result)
    result = await execute_tool(
        "search_transactions",
        {"year": 2026, "month": 3, "merchant": "Whole Foods"},
        CTX,
    )

    assert result["total_count"] == 1
    assert result["showing"] == 1
    assert result["scope"] == "all"
    tx = result["transactions"][0]
    assert tx["merchant"] == "Whole Foods"
    assert tx["category"] == "Groceries"
    assert tx["payer"] == "Alice"
    assert "id" in tx


@pytest.mark.parametrize(
    ("scope", "expected_scope", "expected_person_id"),
    [
        (None, "all", ALICE.id),
        ("household", "household", None),
        ("personal", "personal", ALICE.id),
    ],
)
async def test_search_transactions_scope_resolves_the_lens(
    stub: Stub,
    scope: str | None,
    expected_scope: str,
    expected_person_id: uuid.UUID | None,
) -> None:
    mock_execute = stub(
        "search_transactions", SearchTransactionsResult(transactions=[], total_count=0)
    )
    tool_input: dict[str, object] = {"year": 2026, "month": 3}
    if scope:
        tool_input["scope"] = scope

    await execute_tool("search_transactions", tool_input, CTX)

    command = mock_execute.call_args.args[1]
    assert (command.scope, command.person_id) == (expected_scope, expected_person_id)


async def test_search_transactions_filters_by_tag_and_tag_prefix(stub: Stub) -> None:
    mock_execute = stub(
        "search_transactions", SearchTransactionsResult(transactions=[], total_count=0)
    )
    await execute_tool(
        "search_transactions",
        {"year": 2026, "month": 3, "tag": "discuss", "tag_prefix": "line:"},
        CTX,
    )

    assert mock_execute.call_args.args[1].tag_filter == TagFilter(
        tags=("discuss",), prefix="line:"
    )


async def test_search_transactions_unknown_group_raises(stub: Stub) -> None:
    """An unknown category_group is an error naming the valid groups —
    never a silent unfiltered search."""
    stub("list_category_groups", _category_groups_result())
    with pytest.raises(
        ToolExecutionError,
        match=r"Unknown category group: Pets\. Valid groups: Food & Dining",
    ):
        await execute_tool(
            "search_transactions",
            {"year": 2026, "month": 3, "category_group": "Pets"},
            CTX,
        )


# --- v1.8.1 read tools ---


def _recon_summary(**overrides: object) -> ReconciliationSummary:
    base = ReconciliationSummary(
        start_date=date(2026, 3, 1),
        end_date=date(2026, 3, 31),
        total_household_spending=Decimal("1200.00"),
        total_household_refunds=Decimal("50.00"),
        net_household_spending=Decimal("1150.00"),
        person_summaries=[
            PersonSummary(
                person_id=ALICE.id,
                total_paid=Decimal("700.00"),
                total_share=Decimal("575.00"),
            ),
            PersonSummary(
                person_id=BOB.id,
                total_paid=Decimal("450.00"),
                total_share=Decimal("575.00"),
            ),
        ],
        settlement=SettlementResult(
            amount=Decimal("125.00"),
            from_person_id=BOB.id,
            to_person_id=ALICE.id,
        ),
        category_group_breakdowns=[
            CategoryGroupBreakdown(
                group_id=uuid.uuid4(),
                group_name="Food & Dining",
                total_amount=Decimal("-800.00"),
                transaction_count=12,
                categories=[],
            )
        ],
        transaction_count=42,
        split_transactions=[],
        category_lookup={},
    )
    return evolve(base, **overrides)


async def test_get_tags_wraps_and_truncates(stub: Stub) -> None:

    tags = [f"tag{i}" for i in range(25)]
    stub("get_tags", tags)
    result = await execute_tool("get_tags", {}, CTX)

    assert result["total_count"] == 25
    assert result["showing"] == 20
    assert result["tags"][0] == "tag0"


async def test_get_tags_empty(stub: Stub) -> None:

    stub("get_tags", [])
    result = await execute_tool("get_tags", {}, CTX)

    assert result == {"total_count": 0, "showing": 0, "tags": []}


async def test_get_house_summary_reports_only_the_real_sections(stub: Stub) -> None:

    house = GetHouseResult(
        figures=example_house(ALICE.id, BOB.id),
        example_sections=HOUSE_SECTIONS - {"put_in", "shares", "set_aside"},
        asset=make_co_owned_asset(
            name="Home", qualifying_kinds=frozenset({"repair", "closing"})
        ),
    )
    run = stub("get_house", house)
    result = await execute_tool("get_house_summary", {}, CTX)

    run.assert_awaited_once()
    assert result["example_sections"] == [
        "loans",
        "past_loans",
        "recent_activity",
        "recent_paid",
        "upcoming",
    ]
    assert {"recent_activity", "loans", "upcoming"}.isdisjoint(result)
    assert result["home"] == {
        "name": "Home",
        "qualifying_kinds": ["closing", "repair"],
        "repair_threshold": 500.0,
    }
    shares = result["shares"]
    assert shares["capital"] == {"Alice": 58400.0, "Bob": 41600.0}
    assert shares["percent"] == {"Alice": 58.4, "Bob": 41.6}
    assert shares["history"][-1] == {
        "month": "2026-09",
        "percent": {"Alice": 58.4, "Bob": 41.6},
    }
    assert result["put_in"]["by_kind"]["closing"] == {
        "Alice": 36000.0,
        "Bob": 24000.0,
    }
    set_aside = result["set_aside"]
    assert (
        set_aside["total"],
        set_aside["bank_balance"],
        set_aside["bank_balance_as_of"],
        set_aside["difference"],
    ) == (26980.0, 26830.0, "2026-09-30", -150.0)
    assert set_aside["unspent_deposits"] == {"Alice": 15760.0, "Bob": 11220.0}


async def test_get_house_summary_reports_loans_and_obligations_once_real(
    stub: Stub,
) -> None:

    house = GetHouseResult(
        figures=example_house(ALICE.id, BOB.id),
        example_sections=frozenset(),
        asset=make_co_owned_asset(),
    )
    stub("get_house", house)
    result = await execute_tool("get_house_summary", {}, CTX)

    mortgage, _ = result["loans"]
    assert mortgage == {
        "name": "Mortgage",
        "lender": "Example Bank",
        "kind": "amortizing",
        "principal": 300000.0,
        "balance": 296620.0,
        "rate_percent": 6.0,
        "payment": 1798.65,
        "statement_balance": 296933.98,
        "statement_balance_as_of": "2026-09-15",
        "next_due": "2026-11-01",
        "owner_parts": {"Alice": 1050.41, "Bob": 748.24},
    }
    [bridge] = result["past_loans"]
    assert (bridge["closed_on"], bridge["replaced"]) == ("2026-03-31", True)
    assert [(o["kind"], o["status"], o["due"]) for o in result["upcoming"]] == [
        ("loan_payment", "due", "2026-10-15"),
        ("loan_payment", "due", "2026-11-01"),
        ("property_tax", "due", "2026-11-01"),
    ]
    tax = result["upcoming"][-1]
    assert (tax["is_estimate"], tax["late_after"], tax["shortfall"]) == (
        True,
        "2026-12-10",
        1240.0,
    )
    assert [o["status"] for o in result["recent_paid"]] == ["paid"] * 3


async def test_get_accounts_names_each_owner(stub: Stub) -> None:

    accounts = [
        ListedAccount(make_account(name="Chase", owner_person_id=ALICE.id), False),
        ListedAccount(make_joint_account("Escrow"), True),
    ]
    stub("list_accounts", accounts)
    result = await execute_tool("get_accounts", {}, CTX)

    assert result == {
        "total_count": 2,
        "showing": 2,
        "accounts": [
            {
                "name": "Chase",
                "kind": "personal",
                "owner": "Alice",
                "hand_entered": False,
            },
            {"name": "Escrow", "kind": "joint", "owner": "Joint", "hand_entered": True},
        ],
    }


async def test_get_transaction_history_happy_path(stub: Stub) -> None:

    tx_id = uuid.uuid4()
    edit = make_transaction_edit(
        transaction_id=tx_id,
        old_value="Dining Out",
        new_value="Fast Food",
        edited_by_person_id=BOB.id,
    )
    history = GetTransactionEditsResult(
        edits=[edit],
        import_event=ImportEvent(
            person_id=ALICE.id, imported_at=datetime(2026, 3, 2, tzinfo=UTC)
        ),
    )
    stub("get_transaction_edits", history)
    result = await execute_tool(
        "get_transaction_history", {"transaction_id": str(tx_id)}, CTX
    )

    assert result["total_count"] == 1
    entry = result["edits"][0]
    assert entry["field"] == "category"
    assert entry["old_value"] == "Dining Out"
    assert entry["new_value"] == "Fast Food"
    assert entry["edited_by"] == "Bob"
    assert result["imported"] == {"by": "Alice", "at": "2026-03-02T00:00:00+00:00"}


async def test_get_transaction_history_rejects_bad_uuid() -> None:
    with pytest.raises(ToolExecutionError, match="Invalid transaction ID"):
        await execute_tool("get_transaction_history", {"transaction_id": "nope"}, CTX)


def _category_groups_result() -> object:

    food = make_category_group(name="Food & Dining")
    transfer = make_category_group(name="Transfer", kind="transfer")
    return [
        CategoryGroupWithCategories(
            group=food,
            categories=[
                make_category(
                    name="Groceries", group_id=food.id, include_personal=True
                ),
                make_category(name="Dining Out", group_id=food.id),
            ],
        ),
        CategoryGroupWithCategories(
            group=transfer,
            categories=[
                make_category(name="Credit Card Payment", group_id=transfer.id)
            ],
        ),
    ]


async def test_get_budgets_filters_and_resolves_group_names(stub: Stub) -> None:

    groups = _category_groups_result()
    group_id = groups[0].group.id
    budgets = [
        make_category_group_budget(
            group_id=group_id, monthly_amount=Decimal("700.00"), month=3
        ),
        make_category_group_budget(
            group_id=group_id,
            monthly_amount=Decimal("100.00"),
            month=3,
            person_id=ALICE.id,
        ),
        make_category_group_budget(group_id=group_id, month=4),
        make_category_group_budget(group_id=group_id, month=3, year=2025),
    ]
    stub("list_budgets", budgets)
    stub("list_category_groups", groups)
    result = await execute_tool("get_budgets", {"year": 2026, "month": 3}, CTX)

    assert result["total_count"] == 2
    assert {row["scope"] for row in result["budgets"]} == {"household", "personal"}
    assert result["budgets"][0]["group"] == "Food & Dining"
    assert result["budgets"][0]["amount"] == pytest.approx(700.0)


async def test_get_budgets_scope_household_only(stub: Stub) -> None:

    groups = _category_groups_result()
    group_id = groups[0].group.id
    budgets = [
        make_category_group_budget(group_id=group_id, month=3),
        make_category_group_budget(group_id=group_id, month=3, person_id=ALICE.id),
    ]
    stub("list_budgets", budgets)
    stub("list_category_groups", groups)
    result = await execute_tool(
        "get_budgets",
        {"year": 2026, "month": 3, "scope": "household"},
        CTX,
    )

    assert result["total_count"] == 1
    assert result["budgets"][0]["scope"] == "household"


async def test_get_category_setup_happy_path(stub: Stub) -> None:

    stub("list_category_groups", _category_groups_result())
    stub("list_unmapped_categories", ["Mystery"])
    result = await execute_tool("get_category_setup", {}, CTX)

    group = result["groups"][0]
    assert group["group"] == "Food & Dining"
    assert group["kind"] == "expense"
    assert "Groceries" in group["categories"]
    assert result["groups"][1]["kind"] == "transfer"
    assert result["include_personal_categories"] == ["Groceries"]
    assert result["unmapped_categories"] == ["Mystery"]


async def test_get_upload_history_newest_first_with_limit(stub: Stub) -> None:

    def entry(day: int) -> UploadHistoryEntry:
        return UploadHistoryEntry(
            upload_id=uuid.uuid4(),
            person_id=ALICE.id,
            person_name="Alice",
            filename=f"march-{day}.csv",
            uploaded_at=datetime(2026, 3, day, tzinfo=UTC),
            transaction_count=40 + day,
            household_count=20,
            date_range_start=date(2026, 3, 1),
            date_range_end=date(2026, 3, 31),
        )

    history = [entry(1), entry(5), entry(3)]
    stub("get_upload_history", history)
    result = await execute_tool("get_upload_history", {"limit": 2}, CTX)

    assert result["total_count"] == 3
    assert result["showing"] == 2
    uploads = result["uploads"]
    assert uploads[0]["filename"] == "march-5.csv"
    assert uploads[1]["filename"] == "march-3.csv"
    assert uploads[0]["covers"] == "2026-03-01 to 2026-03-31"


async def test_get_reconciliation_report_concise(stub: Stub) -> None:

    recon = GetReconciliationResult(
        summary=_recon_summary(),
        transactions=[],
        upload_statuses=[],
        unmapped_categories=[],
        persons=PERSONS,
        is_finalized=False,
        finalized_at=None,
        year=2026,
        month=3,
        latest_transaction_month=(2026, 3),
        spending_transactions=[],
        category_kinds={},
        shares={},
    )
    stub("get_reconciliation", recon)
    result = await execute_tool(
        "get_reconciliation_report", {"year": 2026, "month": 3}, CTX
    )

    assert result["month"] == "2026-03"
    assert result["net_household_spending"] == pytest.approx(1150.0)
    assert result["gross_settlement"] == {
        "amount": pytest.approx(125.0),
        "from": "Bob",
        "to": "Alice",
    }
    assert result["persons"][0] == {
        "name": "Alice",
        "paid": pytest.approx(700.0),
        "fair_share": pytest.approx(575.0),
    }
    assert "group_breakdown" not in result
    assert "largest_transactions" not in result
    assert "unmapped_categories" not in result


async def test_get_reconciliation_report_detailed_adds_breakdown_and_rows(
    stub: Stub,
) -> None:

    txns = [
        make_transaction(merchant=f"Store {i}", amount=Decimal(f"-{10 + i}"))
        for i in range(25)
    ]
    recon = GetReconciliationResult(
        summary=_recon_summary(),
        transactions=txns,
        upload_statuses=[],
        unmapped_categories=["Mystery"],
        persons=PERSONS,
        is_finalized=False,
        finalized_at=None,
        year=2026,
        month=3,
        latest_transaction_month=(2026, 3),
        spending_transactions=txns,
        category_kinds={},
        shares={},
    )
    stub("get_reconciliation", recon)
    result = await execute_tool(
        "get_reconciliation_report",
        {"year": 2026, "month": 3, "response_format": "detailed"},
        CTX,
    )

    assert result["group_breakdown"][0]["group"] == "Food & Dining"
    largest = result["largest_transactions"]
    assert len(largest) == 20
    # Sorted by |amount| descending — Store 24 (-34) first.
    assert largest[0]["merchant"] == "Store 24"
    assert result["unmapped_categories"] == ["Mystery"]


async def test_get_reconciliation_report_largest_lists_spending_rows_only(
    stub: Stub,
) -> None:
    """The row list agrees with the totals: transfers, excluded rows, and
    linked settlement legs never rank as the largest transaction."""

    listed = [
        make_transaction(
            merchant="Chase", amount=Decimal(-5000), category="Credit Card Payment"
        ),
        make_transaction(merchant="Venmo", amount=Decimal(-1500), is_settlement=True),
        make_transaction(merchant="Refund me", amount=Decimal(-900), is_excluded=True),
        make_transaction(merchant="Whole Foods", amount=Decimal(-120)),
    ]
    recon = GetReconciliationResult(
        summary=_recon_summary(),
        transactions=listed,
        upload_statuses=[],
        unmapped_categories=[],
        persons=PERSONS,
        is_finalized=False,
        finalized_at=None,
        year=2026,
        month=3,
        latest_transaction_month=(2026, 3),
        spending_transactions=[
            t for t in listed if t.category != "Credit Card Payment"
        ],
        category_kinds={"Credit Card Payment": "transfer"},
        shares={},
    )
    stub("get_reconciliation", recon)
    result = await execute_tool(
        "get_reconciliation_report",
        {"year": 2026, "month": 3, "response_format": "detailed"},
        CTX,
    )

    assert [r["merchant"] for r in result["largest_transactions"]] == ["Whole Foods"]


def _ledger_settlement_record() -> object:

    linked_tx = uuid.uuid4()
    settlement = make_settlement(
        from_person_id=ALICE.id,
        to_person_id=BOB.id,
        amount=Decimal("147.50"),
        notes="rent catch-up",
    )
    return LedgerSettlementRecord(
        record=SettlementRecord(
            settlement=settlement,
            linked_transaction_ids=[linked_tx],
        ),
        application=LedgerSettlement(
            settlement_id=settlement.id,
            portions=(PortionPlan(year=2026, month=3, amount=Decimal("147.50")),),
        ),
    )


async def test_get_settlement_activity_with_outstanding_fetches_candidates(
    stub: Stub,
) -> None:

    settle = evolve(_settle_result(), settlements=[_ledger_settlement_record()])
    merchants = [make_settlement_merchant(name="Venmo", merchant_pattern="venmo")]
    candidate_tx = make_transaction(merchant="Venmo Payment", amount=Decimal("147.50"))
    candidates = [
        SettlementCandidate(
            transaction=candidate_tx,
            score=5,
            match_reasons=("amount match", "merchant match"),
        )
    ]
    stub("get_settle_up_data", settle)
    stub("list_settlement_merchants", merchants)
    find = stub("find_settlement_candidates", candidates)
    result = await execute_tool(
        "get_settlement_activity", {"year": 2026, "month": 3}, CTX
    )

    find.assert_awaited_once()
    payment = result["settlements"][0]
    assert payment["from"] == "Alice"
    assert payment["notes"] == "rent catch-up"
    assert payment["portions"] == [{"month": "2026-03", "amount": pytest.approx(147.5)}]
    assert len(payment["linked_transaction_ids"]) == 1
    cand = result["candidate_transactions"][0]
    assert cand["merchant"] == "Venmo Payment"
    assert cand["score"] == 5
    assert result["settlement_merchants"] == [
        {
            "name": "Venmo",
            "pattern": "venmo",
        }
    ]


async def test_get_settlement_activity_settled_skips_candidates(stub: Stub) -> None:

    settle = evolve(_settle_result(), years=[], months=[])
    stub("get_settle_up_data", settle)
    stub("list_settlement_merchants", [])
    find = stub("find_settlement_candidates", [])
    result = await execute_tool(
        "get_settlement_activity", {"year": 2026, "month": 3}, CTX
    )

    find.assert_not_awaited()
    assert result["year_balance"] is None
    assert result["candidate_transactions"] == []


def _dashboard_result(**overrides: object) -> GetDashboardResult:
    base = GetDashboardResult(
        scope="household",
        current_person_id=None,
        current_month=_recon_summary(),
        upload_statuses=[],
        household_spending_month=Decimal("1150.00"),
        household_spending_ytd=Decimal("3400.00"),
        ytd_net_settlement=None,
        ytd_total_settled=Decimal("500.00"),
        settlement_year=empty_ledger_year(2026),
        outstanding_balance=SettlementResult(
            amount=Decimal("147.50"),
            from_person_id=ALICE.id,
            to_person_id=BOB.id,
        ),
        outstanding_span=((2026, 2), (2026, 3)),
        month_history=[
            MonthHistoryEntry(
                year=2026,
                month=2,
                total_household_spending=Decimal("1000.00"),
                settlement_amount=Decimal("200.00"),
                settlement_remaining=Decimal("50.00"),
                settlement_from_person_id=ALICE.id,
                settlement_to_person_id=BOB.id,
                is_finalized=True,
                settlement_status="partially_settled",
                settled_at=None,
            )
        ],
        persons=PERSONS,
        unmapped_categories=["Mystery"],
        is_finalized=False,
        finalized_at=None,
    )
    return evolve(base, **overrides)


async def test_get_dashboard_summary_household(stub: Stub) -> None:
    stub("get_dashboard", _dashboard_result())
    result = await execute_tool("get_dashboard_summary", {"year": 2026}, CTX)

    assert result["household_spending_ytd"] == pytest.approx(3400.0)
    assert result["outstanding"]["from"] == "Alice"
    assert result["unmapped_category_count"] == 1
    row = result["month_history"][0]
    assert row["month"] == "2026-02"
    assert row["settlement_status"] == "partially_settled"
    assert row["settlement_remaining"] == pytest.approx(50.0)
    assert "my_spending_month" not in result


async def test_get_dashboard_summary_personal_adds_my_fields(stub: Stub) -> None:
    dashboard = _dashboard_result(
        scope="personal",
        current_person_id=ALICE.id,
        my_spending_month=Decimal("400.00"),
        my_household_share_month=Decimal("575.00"),
        my_personal_spending_month=Decimal("125.00"),
        my_spending_ytd=Decimal("1200.00"),
    )

    mock_execute = stub("get_dashboard", dashboard)
    result = await execute_tool(
        "get_dashboard_summary",
        {"year": 2026, "scope": "personal"},
        CTX,
    )

    command = mock_execute.call_args.args[1]
    assert command.person_id == ALICE.id
    assert result["my_spending_month"] == pytest.approx(400.0)
    assert result["my_spending_ytd"] == pytest.approx(1200.0)


async def test_get_adjustments_preview_happy_path(stub: Stub) -> None:

    preview = PreviewAdjustmentsResult(
        adjustments=[
            Adjustment(
                dedup_id="adj-1",
                source_transaction_id=uuid.uuid4(),
                date=date(2026, 3, 14),
                merchant="Whole Foods",
                category="Groceries",
                amount=Decimal("-41.71"),
                account="Adjustments",
            )
        ],
        person_name="Alice",
        adjustment_count=1,
    )
    mock_preview = stub("preview_adjustments", preview)
    result = await execute_tool(
        "get_adjustments_preview", {"year": 2026, "month": 3}, CTX
    )

    command = mock_preview.call_args.args[1]
    assert command.person_id == ALICE.id
    assert result["person"] == "Alice"
    assert result["total_count"] == 1
    row = result["adjustments"][0]
    assert row["merchant"] == "Whole Foods"
    assert row["account"] == "Adjustments"
    assert row["amount"] == pytest.approx(-41.71)


@pytest.mark.parametrize(
    ("tool_input", "expected_person_id"),
    [
        ({"year": 2026}, None),
        ({"year": 2026, "scope": "household"}, None),
        ({"year": 2026, "scope": "personal"}, ALICE.id),
    ],
)
async def test_spending_trends_scope_resolves_current_user(
    stub: Stub, tool_input: dict[str, object], expected_person_id: uuid.UUID | None
) -> None:
    mock_execute = stub(
        "get_spending_trends",
        GetSpendingTrendsResult(
            year=2026,
            month=3,
            trends=SpendingTrends(
                monthly_group_spending=[], monthly_totals=[], group_summaries=[]
            ),
            comparison_cards=[],
            category_comparisons=[],
            month_flow=SpendingFlow([], []),
            ytd_flow=SpendingFlow([], []),
            persons=PERSONS,
            upload_statuses=[],
        ),
    )
    result = await execute_tool("get_spending_trends", tool_input, CTX)

    command = mock_execute.call_args.args[1]
    assert command.person_id == expected_person_id
    assert result["scope"] == command.scope


@pytest.mark.parametrize("tool", ["get_spending_trends", "get_budget_overview"])
async def test_person_scoped_tools_reject_unknown_scope(tool: str) -> None:
    """`all` is a valid scope for sibling tools but not here — it must fail
    loudly instead of silently running the household lens."""
    with pytest.raises(ValidationError, match="scope must be"):
        await execute_tool(tool, {"year": 2026, "month": 3, "scope": "all"}, CTX)


@pytest.mark.parametrize("scope", ["mine", ["household"]])
async def test_search_transactions_rejects_unknown_scope(scope: object) -> None:
    """An off-enum scope must fail loudly rather than silently searching the
    default lens and echoing the bogus label back. A non-string (list) input
    is rejected the same way, not with a TypeError."""
    with pytest.raises(ValidationError, match="scope must be"):
        await handle_search_transactions(
            {"year": 2026, "month": 3, "scope": scope}, CTX
        )
