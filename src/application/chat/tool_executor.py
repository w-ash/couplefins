"""Chat tool handlers — each dispatches to existing use cases.

Each tool call runs its own execute_use_case() with a fresh UoW,
matching the existing pattern where use cases own their transaction
boundaries. Results are projected into concise summary dicts — not
raw entity dumps.

Mutation tools (update_budget, update_transaction_split,
bulk_update_transactions) store a pending action and return a
confirmation prompt — they never execute directly. Execution happens
via the confirmation path in the route handler.

Dispatch lives in registry.py — handlers here are wired to tool names
via ToolSpec entries, never called by name from this module.
"""

from collections.abc import Awaitable, Callable, Iterable, Mapping
from decimal import Decimal
from itertools import starmap
from typing import Concatenate, Protocol, cast, get_args
from uuid import UUID

from src.application.chat.pending_actions import Commit, propose
from src.application.chat.protocols import ToolContext
from src.application.chat.user_data import UserData, wrap
from src.application.runner import execute_use_case
from src.application.use_cases._shared.command_validators import (
    PersonScope,
    Scope,
    as_validation_error,
    assert_positive_decimal,
    person_for_scope,
)
from src.application.use_cases._shared.entity_lookup import require_all
from src.application.use_cases._shared.finalization import (
    assert_months_open,
    load_period_status,
    months_of,
)
from src.application.use_cases._shared.reconciliation_context import (
    load_reconciliation_context,
)
from src.application.use_cases._shared.settlement_math import load_ledger
from src.application.use_cases._shared.settlement_records import (
    derive_direction_from_legs,
)
from src.application.use_cases._shared.transaction_pipeline import (
    NO_PAYER_SPLIT,
    reject_joint_rows,
)
from src.application.use_cases._shared.transaction_reads import TagFilter
from src.application.use_cases.accounts import list_accounts
from src.application.use_cases.adjustments import (
    ExportAdjustmentsCommand,
    PreviewAdjustmentsResult,
    preview_adjustments,
)
from src.application.use_cases.budgets import (
    CopyBudgetsCommand,
    GetBudgetOverviewCommand,
    GetBudgetOverviewResult,
    SaveBudgetCommand,
    copy_budgets,
    delete_budget,
    get_budget_overview,
    list_budgets,
    save_budget,
)
from src.application.use_cases.categories import (
    CategoryGroupWithCategories,
    CreateCategoryGroupCommand,
    MappingEntry,
    UpdateCategoryGroupCommand,
    bulk_update_mappings,
    create_category_group,
    delete_category_group,
    list_category_groups,
    list_unmapped_categories,
    update_category,
    update_category_group,
)
from src.application.use_cases.dashboard import (
    GetDashboardCommand,
    GetDashboardResult,
    get_dashboard,
)
from src.application.use_cases.house import (
    HOUSE_SECTIONS,
    GetHouseResult,
    get_house,
)
from src.application.use_cases.insights import (
    GetSpendingTrendsCommand,
    GetSpendingTrendsResult,
    get_spending_trends,
)
from src.application.use_cases.periods import (
    FinalizePeriodCommand,
    UnfinalizePeriodCommand,
    finalize_period,
    unfinalize_period,
)
from src.application.use_cases.reconciliation import (
    GetReconciliationCommand,
    GetReconciliationResult,
    get_reconciliation,
)
from src.application.use_cases.settle_up import (
    GetSettleUpDataCommand,
    GetSettleUpDataResult,
    get_settle_up_data,
)
from src.application.use_cases.settlement_merchants import (
    CreateSettlementMerchantCommand,
    create_settlement_merchant,
    delete_settlement_merchant,
    list_settlement_merchants,
)
from src.application.use_cases.settlements import (
    FindSettlementCandidatesCommand,
    RecordSettlementCommand,
    RecordWaivedSettlementCommand,
    delete_settlement,
    find_settlement_candidates,
    mark_transaction_as_settlement,
    record_settlement,
    record_waived_settlement,
    unlink_settlement_transaction,
)
from src.application.use_cases.transactions import (
    BulkModifyTagsCommand,
    BulkUpdateTransactionsCommand,
    GetTransactionEditsResult,
    SearchTransactionsCommand,
    SearchTransactionsResult,
    SplitEntry,
    TagAction,
    Unset,
    apply_bulk_tag_changes,
    apply_bulk_transaction_updates,
    get_tags,
    get_transaction_edits,
    search_transactions,
    update_transaction_splits,
    validate_bulk_changes,
)
from src.application.use_cases.uploads import get_upload_history
from src.domain.entities.category_group import CategoryGroup
from src.domain.entities.co_owned_asset import CoOwnedAsset, ordered_kinds
from src.domain.entities.person import Person
from src.domain.entities.transaction import Transaction
from src.domain.exceptions import ToolExecutionError, ValidationError
from src.domain.filters import is_reconciliation_relevant
from src.domain.formatting import FieldValue
from src.domain.house import (
    LoanFigures,
    ObligationFigures,
    OwnerAmount,
    OwnerShare,
    PutInSection,
    SetAsideSection,
    SharesSection,
)
from src.domain.ledger import MonthKey, SettlementLedger
from src.domain.months import assert_month_key, month_label, month_of
from src.domain.reconciliation import SettlementResult
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.split_rules import check_payer_percentage


def _person_name(person_id: UUID | None, persons: list[Person]) -> str:
    """The person's name; "Joint" for a joint row, which has no payer."""
    for p in persons:
        if p.id == person_id:
            return p.name
    return "Joint" if person_id is None else "Unknown"


_MAX_BULK_TRANSACTIONS = 100
_MAX_LIST_ROWS = 20
_DEFAULT_UPLOAD_HISTORY = 12
# Mirrors the SettlementMerchant entity's minimum pattern length.
_MIN_MERCHANT_PATTERN = 2


def _fmt(amount: Decimal) -> float:
    return float(round(amount, 2))


# UserData marks free-text values imported from CSVs or typed by the couple —
# merchant names, notes, tags, category names, upload filenames, settlement
# notes. Category *group* names stay unmarked: they are app-managed config
# the system prompt already lists verbatim and tools match exactly.
# Wrapping/stripping happens at the serialization boundaries — see user_data.py.


# --- Tool handlers ---


def _owed_dict(
    owed: SettlementResult | None, persons: list[Person]
) -> dict[str, object] | None:
    if owed is None:
        return None
    return {
        "amount": _fmt(owed.amount),
        "from": _person_name(owed.from_person_id, persons),
        "to": _person_name(owed.to_person_id, persons),
    }


def _span_dict(
    span: tuple[MonthKey, MonthKey] | None,
) -> dict[str, str] | None:
    if span is None:
        return None
    return {
        "start": f"{span[0][0]}-{span[0][1]:02d}",
        "end": f"{span[1][0]}-{span[1][1]:02d}",
    }


async def handle_settlement_balance(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    year = cast(int | None, tool_input.get("year"))
    month = cast(int | None, tool_input.get("month"))
    if (year is None) != (month is None):
        raise ToolExecutionError(
            "year and month must be provided together, or both omitted"
        )
    if year is None or month is None:
        return await _outstanding_balance_summary(ctx.persons)
    return await _month_settlement_summary(year, month, ctx.persons)


async def _load_ledger(uow: UnitOfWorkProtocol) -> SettlementLedger:
    """The settlement ledger over every month."""
    return (await load_ledger(uow, await load_reconciliation_context(uow))).ledger


async def _outstanding_balance_summary(persons: list[Person]) -> dict[str, object]:
    """The couple's total outstanding balance across all months."""

    ledger = await execute_use_case(_load_ledger)
    span = _span_dict(ledger.span)
    summary: dict[str, object] = {
        "scope": "all_months",
        "outstanding": _owed_dict(ledger.outstanding, persons),
        "outstanding_span": span,
        "remaining_balance": _fmt(
            ledger.outstanding.amount if ledger.outstanding else Decimal(0)
        ),
    }
    if ledger.outstanding:
        summary["net_from"] = _person_name(ledger.outstanding.from_person_id, persons)
        summary["net_to"] = _person_name(ledger.outstanding.to_person_id, persons)
        if span:
            summary["month"] = f"{span['start']} to {span['end']}"
    else:
        summary["status"] = "Nothing outstanding — all months are settled"
    return summary


async def _month_settlement_summary(
    year: int, month: int, persons: list[Person]
) -> dict[str, object]:
    command = GetSettleUpDataCommand(year=year, month=month)
    result: GetSettleUpDataResult = await execute_use_case(get_settle_up_data, command)

    row = next(
        (m for m in result.months if (m.year, m.month) == (year, month)),
        None,
    )
    charged = row.charged if row else None
    balance = row.balance if row else None
    summary: dict[str, object] = {
        "month": f"{result.year}-{result.month:02d}",
        "is_finalized": result.is_finalized,
        "balance": _owed_dict(balance, persons),
        "charged": _owed_dict(charged, persons),
        "paid": _owed_dict(row.paid if row else None, persons),
        "status": str(row.status) if row else "settled",
    }
    if charged is None:
        summary["note"] = "No settlement-relevant charges this month"

    year_row = next((y for y in result.years if y.year == year), None)
    summary["year_balance"] = _owed_dict(
        year_row.balance if year_row else None, persons
    )

    summary["uploads"] = [
        {"person": us.person_name, "uploaded": us.has_uploaded}
        for us in result.upload_statuses
    ]
    return summary


# The Literal members, as runtime values the validator can narrow against.
_SCOPES: tuple[Scope, ...] = get_args(Scope)
_PERSON_SCOPES: tuple[PersonScope, ...] = get_args(PersonScope)


def _scope_from_input[S: str](
    tool_input: dict[str, object], *, allowed: tuple[S, ...], default: S
) -> S:
    """Read `scope`, narrowed to one of `allowed`; the schema enum is not
    enforced before dispatch, so reject anything else here."""
    raw = tool_input.get("scope", default)
    if isinstance(raw, str) and raw in allowed:
        return cast(S, raw)
    options = ", ".join(repr(v) for v in allowed)
    raise ValidationError(f"scope must be one of {options}, got {raw!r}")


def _person_scope(tool_input: dict[str, object]) -> PersonScope:
    return _scope_from_input(tool_input, allowed=_PERSON_SCOPES, default="household")


async def handle_budget_overview(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    scope = _person_scope(tool_input)
    command = GetBudgetOverviewCommand(
        year=cast(int, tool_input["year"]),
        month=cast(int, tool_input["month"]),
        scope=scope,
        person_id=person_for_scope(scope, ctx.current_user),
    )
    result: GetBudgetOverviewResult = await execute_use_case(
        get_budget_overview, command
    )

    overview = result.overview
    groups: list[dict[str, object]] = []
    over_budget: list[str] = []
    for gs in overview.group_statuses:
        entry: dict[str, object] = {
            "name": gs.group_name,
            "spent": _fmt(gs.monthly_spent),
            "budget": _fmt(gs.monthly_budget)
            if gs.monthly_budget is not None
            else None,
            "health": gs.monthly_health,
        }
        groups.append(entry)
        if gs.monthly_health == "over_budget":
            over_budget.append(gs.group_name)

    return {
        "month": f"{overview.year}-{overview.month:02d}",
        "scope": scope,
        "groups": groups,
        "total_spent": _fmt(overview.total_monthly_spent),
        "total_budget": _fmt(overview.total_monthly_budget),
        "over_budget": over_budget,
    }


async def handle_search_transactions(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    group_id: UUID | None = None
    group_name = cast(str | None, tool_input.get("category_group"))
    if group_name:
        group_id = (await _require_group(group_name)).id

    scope: Scope = _scope_from_input(tool_input, allowed=_SCOPES, default="all")
    tag = cast(str | None, tool_input.get("tag"))
    command = SearchTransactionsCommand(
        year=cast(int, tool_input["year"]),
        month=cast(int, tool_input["month"]),
        merchant=cast(str | None, tool_input.get("merchant")),
        category_group_id=group_id,
        tag_filter=TagFilter(
            tags=(tag,) if tag else None,
            prefix=cast(str | None, tool_input.get("tag_prefix")),
        ),
        scope=scope,
        person_id=person_for_scope(scope, ctx.current_user),
    )
    result: SearchTransactionsResult = await execute_use_case(
        search_transactions, command
    )

    txns: list[dict[str, object]] = []
    for t in result.transactions:
        split = f"{t.payer_percentage}/{100 - t.payer_percentage}"
        txns.append({
            "id": str(t.id),
            "date": t.date.isoformat(),
            "merchant": UserData(t.merchant),
            "amount": _fmt(t.amount),
            "category": UserData(t.category),
            "payer": _person_name(t.payer_person_id, ctx.persons),
            "split": split,
            "household": t.household,
        })
    return {
        "scope": scope,
        "total_count": result.total_count,
        "showing": len(txns),
        "transactions": txns,
    }


def _find_group_in(
    groups: list[CategoryGroupWithCategories], name: str
) -> CategoryGroup | None:
    name_lower = name.lower()
    return next(
        (item.group for item in groups if item.group.name.lower() == name_lower),
        None,
    )


def _require_group_in(
    groups: list[CategoryGroupWithCategories], name: str
) -> CategoryGroup:
    """Resolve a category group name, with an actionable error."""
    match = _find_group_in(groups, name)
    if match is None:
        valid = ", ".join(item.group.name for item in groups)
        raise ToolExecutionError(
            f"Unknown category group: {name}. Valid groups: {valid}"
        )
    return match


async def _require_group(name: str) -> CategoryGroup:
    return _require_group_in(await execute_use_case(list_category_groups), name)


async def handle_spending_by_group(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    result = await handle_budget_overview(tool_input, ctx)
    groups_list = cast(list[dict[str, object]], result["groups"])
    groups: list[dict[str, object]] = [
        {"name": g["name"], "spent": g["spent"]} for g in groups_list
    ]
    return {
        "month": result["month"],
        "groups": groups,
        "total": result["total_spent"],
    }


async def handle_spending_trends(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    scope = _person_scope(tool_input)
    command = GetSpendingTrendsCommand(
        year=cast(int, tool_input["year"]),
        # The answer reports one year; skip the comparison year's fetch.
        with_comparison=False,
        scope=scope,
        person_id=person_for_scope(scope, ctx.current_user),
    )
    result: GetSpendingTrendsResult = await execute_use_case(
        get_spending_trends, command
    )

    groups: dict[str, list[dict[str, object]]] = {}
    for mg in result.trends.monthly_group_spending:
        groups.setdefault(mg.group_name, []).append({
            "month": f"{result.year}-{mg.month:02d}",
            "amount": _fmt(mg.amount),
        })

    return {
        "year": result.year,
        "scope": scope,
        "groups": [{"name": name, "months": months} for name, months in groups.items()],
        "top_merchants_ytd": [
            {
                "merchant": UserData(m.merchant),
                "amount": _fmt(m.amount),
                "transactions": m.transaction_count,
            }
            for m in result.ytd_flow.top_merchants
        ],
    }


async def handle_dashboard_status(
    tool_input: dict[str, object],
    _ctx: ToolContext,
) -> dict[str, object]:
    command = GetSettleUpDataCommand(
        year=cast(int, tool_input["year"]),
        month=cast(int, tool_input["month"]),
    )
    result: GetSettleUpDataResult = await execute_use_case(get_settle_up_data, command)

    return {
        "month": f"{result.year}-{result.month:02d}",
        "uploads": [
            {
                "person": us.person_name,
                "uploaded": us.has_uploaded,
                "count": us.upload_count,
            }
            for us in result.upload_statuses
        ],
        "is_finalized": result.is_finalized,
        "transaction_count": result.transaction_count,
        "finalization_warnings": result.finalization_warnings,
    }


async def handle_get_tags(
    _tool_input: dict[str, object],
    _ctx: ToolContext,
) -> dict[str, object]:
    tags = await execute_use_case(get_tags)
    shown = tags[:_MAX_LIST_ROWS]
    return {
        "total_count": len(tags),
        "showing": len(shown),
        "tags": [UserData(t) for t in shown],
    }


async def handle_get_accounts(
    _tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    accounts = await execute_use_case(list_accounts)
    shown = accounts[:_MAX_LIST_ROWS]
    return {
        "total_count": len(accounts),
        "showing": len(shown),
        "accounts": [
            {
                "name": UserData(a.name),
                "kind": a.kind,
                "owner": _person_name(a.owner_person_id, ctx.persons),
            }
            for a in shown
        ],
    }


class _Owned(Protocol):
    @property
    def person_id(self) -> UUID: ...


def _by_person[T: _Owned](
    owners: Iterable[T], persons: list[Person], value: Callable[[T], Decimal]
) -> dict[str, float]:
    """One owner list as {owner name: value}."""
    return {_person_name(o.person_id, persons): _fmt(value(o)) for o in owners}


def _amounts(owners: Iterable[OwnerAmount], persons: list[Person]) -> dict[str, float]:
    return _by_person(owners, persons, lambda a: a.amount)


def _percents(owners: Iterable[OwnerShare], persons: list[Person]) -> dict[str, float]:
    return _by_person(owners, persons, lambda o: o.percent)


def _shares_summary(shares: SharesSection, persons: list[Person]) -> dict[str, object]:
    return {
        "total_capital": _fmt(shares.total_capital),
        "capital": _by_person(shares.now, persons, lambda o: o.capital),
        "percent": _percents(shares.now, persons),
        "history": [
            {
                "month": f"{p.year}-{p.month:02d}",
                "percent": _percents(p.owners, persons),
            }
            for p in shares.history[-_MAX_LIST_ROWS:]
        ],
    }


def _put_in_summary(put_in: PutInSection, persons: list[Person]) -> dict[str, object]:
    return {
        "by_kind": {k.kind: _amounts(k.amounts, persons) for k in put_in.kinds},
        "totals": _amounts(put_in.totals, persons),
        "total": _fmt(put_in.total),
    }


def _set_aside_summary(
    set_aside: SetAsideSection, persons: list[Person]
) -> dict[str, object]:
    as_of = set_aside.bank_balance_as_of
    return {
        "pots": [
            {"name": UserData(b.name), "balance": _fmt(b.balance)}
            for b in set_aside.buckets
        ],
        "total": _fmt(set_aside.total),
        "bank_balance": (
            None if set_aside.bank_balance is None else _fmt(set_aside.bank_balance)
        ),
        "bank_balance_as_of": as_of.isoformat() if as_of else None,
        "difference": (
            None if set_aside.difference is None else _fmt(set_aside.difference)
        ),
        "unspent_deposits": _by_person(set_aside.owners, persons, lambda o: o.unspent),
    }


def _loan_summary(loan: LoanFigures, persons: list[Person]) -> dict[str, object]:
    summary: dict[str, object] = {
        "name": UserData(loan.name),
        "lender": UserData(loan.lender),
        "kind": loan.kind,
        "principal": _fmt(loan.principal),
        "balance": _fmt(loan.balance),
        "rate_percent": _fmt(loan.rate_percent),
        "payment": _fmt(loan.payment),
        "statement_balance": _fmt(loan.statement_balance),
        "statement_balance_as_of": loan.statement_balance_as_of.isoformat(),
    }
    if loan.closed_on is None:
        summary["next_due"] = loan.next_due.isoformat() if loan.next_due else None
        summary["owner_parts"] = _amounts(loan.owner_parts, persons)
    else:
        summary["closed_on"] = loan.closed_on.isoformat()
        summary["replaced"] = loan.replaced_by_loan_id is not None
    return summary


def _obligation_summary(obligation: ObligationFigures) -> dict[str, object]:
    late_after = obligation.late_after
    return {
        "description": UserData(obligation.name),
        "kind": obligation.kind,
        "status": obligation.status,
        "amount": _fmt(obligation.amount),
        "is_estimate": obligation.is_estimate,
        "due": obligation.due.isoformat(),
        "late_after": late_after.isoformat() if late_after else None,
        "pays_from": UserData(obligation.pays_from) if obligation.pays_from else None,
        "shortfall": (
            None if obligation.shortfall is None else _fmt(obligation.shortfall)
        ),
    }


def _home_summary(asset: CoOwnedAsset | None) -> dict[str, object] | None:
    if asset is None:
        return None
    return {
        "name": UserData(asset.name),
        "qualifying_kinds": ordered_kinds(asset.qualifying_kinds),
        "repair_threshold": _fmt(asset.repair_threshold),
    }


async def handle_get_house_summary(
    _tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    house: GetHouseResult = await execute_use_case(get_house)
    figures, real = house.figures, HOUSE_SECTIONS - house.example_sections
    summary: dict[str, object] = {
        "as_of": figures.as_of.isoformat(),
        "example_sections": sorted(house.example_sections),
        "home": _home_summary(house.asset),
    }
    if "shares" in real:
        summary["shares"] = _shares_summary(figures.shares, ctx.persons)
    if "put_in" in real:
        summary["put_in"] = _put_in_summary(figures.put_in, ctx.persons)
    if "set_aside" in real:
        summary["set_aside"] = _set_aside_summary(figures.set_aside, ctx.persons)
    if "loans" in real:
        summary["loans"] = [_loan_summary(loan, ctx.persons) for loan in figures.loans]
    if "past_loans" in real:
        summary["past_loans"] = [
            _loan_summary(loan, ctx.persons) for loan in figures.past_loans
        ]
    if "upcoming" in real:
        summary["upcoming"] = [
            _obligation_summary(o) for o in figures.upcoming[:_MAX_LIST_ROWS]
        ]
    if "recent_paid" in real:
        summary["recent_paid"] = [_obligation_summary(o) for o in figures.recent_paid]
    return summary


async def handle_get_transaction_history(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    transaction_id = _uuid(tool_input["transaction_id"], "transaction ID")

    result: GetTransactionEditsResult = await execute_use_case(
        get_transaction_edits, transaction_id
    )

    shown = result.edits[:_MAX_LIST_ROWS]
    edits: list[dict[str, object]] = [
        {
            "field": e.field_name,
            "old_value": UserData(e.old_value),
            "new_value": UserData(e.new_value),
            "edited_at": e.edited_at.isoformat(),
            "edited_by": (
                _person_name(e.edited_by_person_id, ctx.persons)
                if e.edited_by_person_id
                else None
            ),
        }
        for e in shown
    ]
    imported: dict[str, object] | None = None
    if result.import_event is not None:
        imported = {
            "by": _person_name(result.import_event.person_id, ctx.persons),
            "at": result.import_event.imported_at.isoformat(),
        }
    return {
        "transaction_id": str(transaction_id),
        "total_count": len(result.edits),
        "showing": len(shown),
        "edits": edits,
        "imported": imported,
    }


async def handle_get_budgets(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    year = cast(int, tool_input["year"])
    month = cast(int | None, tool_input.get("month"))
    scope = cast(str, tool_input.get("scope", "all"))

    budgets = await execute_use_case(list_budgets, ctx.current_user.id)
    groups = await execute_use_case(list_category_groups)
    group_names = {item.group.id: item.group.name for item in groups}

    rows: list[dict[str, object]] = []
    for b in sorted(budgets, key=lambda b: (b.month, b.person_id is not None)):
        if b.year != year or (month is not None and b.month != month):
            continue
        b_scope = "household" if b.person_id is None else "personal"
        if scope not in {"all", b_scope}:
            continue
        rows.append({
            "group": group_names.get(b.group_id, "Unknown"),
            "amount": _fmt(b.monthly_amount),
            "month": f"{b.year}-{b.month:02d}",
            "scope": b_scope,
        })
    return {
        "year": year,
        "scope": scope,
        "total_count": len(rows),
        "showing": min(len(rows), _MAX_LIST_ROWS),
        "budgets": rows[:_MAX_LIST_ROWS],
    }


async def handle_get_category_setup(
    _tool_input: dict[str, object],
    _ctx: ToolContext,
) -> dict[str, object]:
    groups = await execute_use_case(list_category_groups)
    unmapped = await execute_use_case(list_unmapped_categories)
    return {
        "groups": [
            {
                "group": item.group.name,
                "kind": item.group.kind,
                "categories": [UserData(c.name) for c in item.categories],
            }
            for item in groups
        ],
        "include_personal_categories": [
            UserData(c.name)
            for item in groups
            for c in item.categories
            if c.include_personal
        ],
        "unmapped_categories": [UserData(name) for name in unmapped],
    }


async def handle_get_upload_history(
    tool_input: dict[str, object],
    _ctx: ToolContext,
) -> dict[str, object]:
    limit = max(
        1,
        min(
            cast(int, tool_input.get("limit", _DEFAULT_UPLOAD_HISTORY)), _MAX_LIST_ROWS
        ),
    )
    entries = await execute_use_case(get_upload_history)
    newest_first = sorted(entries, key=lambda e: e.uploaded_at, reverse=True)
    shown = newest_first[:limit]
    return {
        "total_count": len(entries),
        "showing": len(shown),
        "uploads": [
            {
                "person": e.person_name,
                "filename": UserData(e.filename),
                "uploaded_at": e.uploaded_at.isoformat(),
                "covers": (
                    f"{e.date_range_start.isoformat()} to "
                    f"{e.date_range_end.isoformat()}"
                    if e.date_range_start and e.date_range_end
                    else None
                ),
                "transaction_count": e.transaction_count,
                "household_count": e.household_count,
            }
            for e in shown
        ],
    }


async def handle_get_reconciliation_report(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    year = cast(int, tool_input["year"])
    month = cast(int, tool_input["month"])
    response_format = cast(str, tool_input.get("response_format", "concise"))

    command = GetReconciliationCommand.from_month(year, month)
    result: GetReconciliationResult = await execute_use_case(
        get_reconciliation, command
    )
    s = result.summary

    summary: dict[str, object] = {
        "month": f"{year}-{month:02d}",
        "total_household_spending": _fmt(s.total_household_spending),
        "total_refunds": _fmt(s.total_household_refunds),
        "net_household_spending": _fmt(s.net_household_spending),
        "transaction_count": s.transaction_count,
        "persons": [
            {
                "name": _person_name(ps.person_id, ctx.persons),
                "paid": _fmt(ps.total_paid),
                "fair_share": _fmt(ps.total_share),
            }
            for ps in s.person_summaries
        ],
        # The month's gross position before payments — the running balance
        # lives in get_settlement_balance.
        "gross_settlement": _owed_dict(s.settlement, ctx.persons),
        "uploads": [
            {"person": us.person_name, "uploaded": us.has_uploaded}
            for us in result.upload_statuses
        ],
    }
    if result.unmapped_categories:
        summary["unmapped_categories"] = [
            UserData(name) for name in result.unmapped_categories
        ]
    if response_format == "detailed":
        summary["group_breakdown"] = [
            {
                "group": b.group_name,
                "total": _fmt(b.total_amount),
                "transaction_count": b.transaction_count,
            }
            for b in s.category_group_breakdowns
        ]
        # Spending rows only, so the list agrees with the totals above.
        spending_rows = [
            t for t in result.spending_transactions if is_reconciliation_relevant(t)
        ]
        largest = sorted(spending_rows, key=lambda t: abs(t.amount), reverse=True)[
            :_MAX_LIST_ROWS
        ]
        summary["largest_transactions"] = [
            {
                "id": str(t.id),
                "date": t.date.isoformat(),
                "merchant": UserData(t.merchant),
                "amount": _fmt(t.amount),
                "category": UserData(t.category),
                "payer": _person_name(t.payer_person_id, ctx.persons),
                "split": f"{t.payer_percentage}/{100 - t.payer_percentage}",
            }
            for t in largest
        ]
    return summary


async def handle_get_settlement_activity(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    year = cast(int, tool_input["year"])
    month = cast(int, tool_input["month"])

    settle_command = GetSettleUpDataCommand(year=year, month=month)
    data: GetSettleUpDataResult = await execute_use_case(
        get_settle_up_data, settle_command
    )
    merchants = await execute_use_case(list_settlement_merchants)

    # settlements is chronological ascending — newest first for chat.
    newest_first = list(reversed(data.settlements))
    shown = newest_first[:_MAX_LIST_ROWS]
    settlements: list[dict[str, object]] = []
    for lr in shown:
        s = lr.record.settlement
        settlements.append({
            "id": str(s.id),
            "amount": _fmt(s.amount),
            "from": _person_name(s.from_person_id, ctx.persons),
            "to": _person_name(s.to_person_id, ctx.persons),
            "settled_at": s.settled_at.date().isoformat(),
            "method": UserData(s.method) if s.method else None,
            "notes": UserData(s.notes) if s.notes else None,
            "is_waived": s.is_waived,
            # Stored per-month portions — the math, not an annotation.
            "portions": [
                {"month": f"{p.year}-{p.month:02d}", "amount": _fmt(p.amount)}
                for p in lr.application.portions
            ],
            "linked_transaction_ids": [
                str(tid) for tid in lr.record.linked_transaction_ids
            ],
        })

    # Candidate transactions only make sense against an amount to settle —
    # match the UI, which searches for the selected year's balance.
    year_row = next((row for row in data.years if row.year == year), None)
    year_balance = year_row.balance if year_row else None
    candidates: list[dict[str, object]] = []
    if year_balance is not None:
        cand_command = FindSettlementCandidatesCommand(amount=year_balance.amount)
        found = await execute_use_case(find_settlement_candidates, cand_command)
        candidates = [
            {
                "transaction_id": str(c.transaction.id),
                "date": c.transaction.date.isoformat(),
                "merchant": UserData(c.transaction.merchant),
                "amount": _fmt(c.transaction.amount),
                "score": c.score,
                "match_reasons": list(c.match_reasons),
            }
            for c in found[:_MAX_LIST_ROWS]
        ]

    return {
        "month": f"{year}-{month:02d}",
        "year_balance": _owed_dict(year_balance, ctx.persons),
        "year_span": _span_dict(year_row.span if year_row else None),
        "settlements_total": len(data.settlements),
        "settlements_showing": len(shown),
        "settlements": settlements,
        "candidate_transactions": candidates,
        "settlement_merchants": [
            {"name": UserData(m.name), "pattern": UserData(m.merchant_pattern)}
            for m in merchants
        ],
    }


async def handle_get_dashboard_summary(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    year = cast(int, tool_input["year"])
    month = cast(int | None, tool_input.get("month"))
    scope = _person_scope(tool_input)

    command = GetDashboardCommand(
        year=year,
        month=month,
        scope=scope,
        person_id=person_for_scope(scope, ctx.current_user),
    )
    result: GetDashboardResult = await execute_use_case(get_dashboard, command)

    summary: dict[str, object] = {
        "year": year,
        "scope": scope,
        "household_spending_month": _fmt(result.household_spending_month),
        "household_spending_ytd": _fmt(result.household_spending_ytd),
        "ytd_total_settled": _fmt(result.ytd_total_settled),
        "outstanding": _owed_dict(result.outstanding_balance, ctx.persons),
        "outstanding_span": _span_dict(result.outstanding_span),
        "unmapped_category_count": len(result.unmapped_categories),
        "month_history": [
            {
                "month": f"{e.year}-{e.month:02d}",
                "household_spending": _fmt(e.total_household_spending),
                "settlement_gross": _fmt(e.settlement_amount),
                "settlement_remaining": _fmt(e.settlement_remaining),
                "settlement_status": e.settlement_status,
                "finalized": e.is_finalized,
            }
            for e in result.month_history
        ],
    }
    if scope == "personal":
        for key, value in {
            "my_spending_month": result.my_spending_month,
            "my_household_share_month": result.my_household_share_month,
            "my_personal_spending_month": result.my_personal_spending_month,
            "my_spending_ytd": result.my_spending_ytd,
        }.items():
            if value is not None:
                summary[key] = _fmt(value)
    return summary


async def handle_get_adjustments_preview(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    year = cast(int, tool_input["year"])
    month = cast(int, tool_input["month"])

    command = ExportAdjustmentsCommand(
        person_id=ctx.current_user.id, year=year, month=month
    )
    result: PreviewAdjustmentsResult = await execute_use_case(
        preview_adjustments, command
    )
    shown = result.adjustments[:_MAX_LIST_ROWS]
    return {
        "month": f"{year}-{month:02d}",
        "person": result.person_name,
        "total_count": result.adjustment_count,
        "showing": len(shown),
        "adjustments": [
            {
                "date": a.date.isoformat(),
                "merchant": UserData(a.merchant),
                "category": UserData(a.category),
                "amount": _fmt(a.amount),
                "account": UserData(a.account),
            }
            for a in shown
        ],
    }


# --- Mutation handlers (two-phase: propose a commit, never run it) ---


def _runs[**P](
    use_case: Callable[Concatenate[UnitOfWorkProtocol, P], Awaitable[object]],
    /,
    *args: P.args,
    **kwargs: P.kwargs,
) -> Commit:
    """A commit that runs one use case and reports nothing more."""

    async def commit() -> dict[str, object]:
        await execute_use_case(use_case, *args, **kwargs)
        return {}

    return commit


def _parse_covered_months(tool_input: dict[str, object]) -> list[tuple[int, int]]:
    """Parse the optional covered_months list of "YYYY-MM" strings."""
    raw = cast(list[str], tool_input.get("covered_months") or [])
    parsed: list[tuple[int, int]] = []
    for value in raw:
        try:
            year_str, month_str = value.split("-")
            year, month = int(year_str), int(month_str)
            assert_month_key(year, month)
        except ValueError as e:
            raise ToolExecutionError(
                f"Invalid covered month {value!r} — use YYYY-MM"
            ) from e
        parsed.append((year, month))
    return parsed


def _uuid(raw: object, what: str) -> UUID:
    """An ID the model sent. Raise ToolExecutionError when it is not a UUID."""
    try:
        return UUID(str(raw))
    except ValueError as e:
        raise ToolExecutionError(f"Invalid {what}: {raw}") from e


async def _fetch_transactions(
    uow: UnitOfWorkProtocol, ids: list[UUID]
) -> dict[UUID, Transaction]:
    return await require_all(uow.transactions.get_by_ids, ids, "Transaction")


async def _check_category_exists(uow: UnitOfWorkProtocol, category: str) -> None:
    """Raise ValidationError if the category does not exist."""
    if await uow.categories.get_by_name(category) is None:
        raise ValidationError(f"Unknown category: {category}")


async def handle_update_budget(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    group_name = cast(str, tool_input["group_name"])
    amount = cast(int | float, tool_input["amount"])
    year = cast(int, tool_input["year"])
    month = cast(int, tool_input["month"])
    scope = _person_scope(tool_input)

    await execute_use_case(assert_months_open, {(year, month)})
    command = SaveBudgetCommand(
        group_id=(await _require_group(group_name)).id,
        monthly_amount=Decimal(str(amount)),
        year=year,
        month=month,
        person_id=person_for_scope(scope, ctx.current_user),
    )

    async def commit() -> dict[str, object]:
        budget = await execute_use_case(save_budget, command)
        return {"budget_id": str(budget.id)}

    description = (
        f"Set {group_name} budget to ${amount:,.2f} "
        f"for {month_label(year, month)} ({scope})"
    )
    details: dict[str, object] = {
        "group_name": group_name,
        "amount": amount,
        "year": year,
        "month": month,
        "scope": scope,
    }
    return propose(
        ctx.current_user,
        tool_input,
        description,
        details,
        commit,
        tool="update_budget",
    )


def _parse_split_entries(tool_input: dict[str, object]) -> list[SplitEntry]:
    """The `splits` entries, each with a valid id and payer percentage."""
    raw_entries = cast(list[dict[str, object]], tool_input.get("splits") or [])
    if not raw_entries:
        raise ToolExecutionError("Provide a splits array")
    if len(raw_entries) > _MAX_BULK_TRANSACTIONS:
        raise ToolExecutionError(
            f"Maximum {_MAX_BULK_TRANSACTIONS} splits per call, got {len(raw_entries)}"
        )

    entries: list[SplitEntry] = []
    for raw in raw_entries:
        payer_percentage = cast(int, raw["payer_percentage"])
        as_validation_error(check_payer_percentage, payer_percentage)
        entries.append(
            SplitEntry(
                _uuid(raw.get("transaction_id"), "transaction ID"), payer_percentage
            )
        )
    return entries


async def handle_update_transaction_split(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    entries = _parse_split_entries(tool_input)

    # Fetch all transactions + check finalization in a single UoW.
    async def _fetch(uow: UnitOfWorkProtocol) -> list[dict[str, object]]:
        by_id = await _fetch_transactions(uow, [e.transaction_id for e in entries])
        await assert_months_open(uow, months_of(by_id.values()))
        reject_joint_rows(by_id.values(), NO_PAYER_SPLIT)
        rows: list[dict[str, object]] = []
        for entry in entries:
            tx = by_id[entry.transaction_id]
            rows.append({
                "merchant": UserData(tx.merchant),
                "date": tx.date.isoformat(),
                "amount": _fmt(tx.amount),
                "payer": _person_name(tx.payer_person_id, ctx.persons),
                "current_split": f"{tx.payer_percentage}/{100 - tx.payer_percentage}",
                "new_split": f"{entry.payer_percentage}/{100 - entry.payer_percentage}",
            })
        return rows

    rows = await execute_use_case(_fetch)

    async def commit() -> dict[str, object]:
        count = await execute_use_case(
            update_transaction_splits, entries, ctx.current_user.id
        )
        return {"updated_count": count}

    if len(rows) == 1:
        row = rows[0]
        # Descriptions are model-facing prose — f-string interpolation would
        # lose the UserData marker, so wrap user-originated values inline.
        description = (
            f"Change {wrap(cast(str, row['merchant']))} ({row['date']}) "
            f"split from {row['current_split']} to {row['new_split']}"
        )
    else:
        new_splits = {cast(str, r["new_split"]) for r in rows}
        suffix = f" to {next(iter(new_splits))}" if len(new_splits) == 1 else ""
        description = f"Change splits on {len(rows)} transactions{suffix}"

    # A single split keeps its row's keys flat: the web card renders them.
    details: dict[str, object] = {"splits": rows, "count": len(rows)}
    if len(rows) == 1:
        details.update(rows[0])
    return propose(
        ctx.current_user,
        tool_input,
        description,
        details,
        commit,
        tool="update_transaction_split",
    )


_NO_DEPOSITOR = "none"
# The bulk tool's changes that are not row fields of the same name.
_NOT_FIELDS = frozenset({"tags", "depositor", "owner_shares"})


def _resolve_joint_changes(
    changes: dict[str, object], persons: list[Person]
) -> tuple[dict[str, FieldValue], list[str]]:
    """The joint-row changes as update fields keyed by person id, and their
    descriptions.

    `depositor` becomes `depositor_person_id` (None for "none");
    `owner_shares` becomes `owner_shares` by id (None for an empty object).
    """
    resolved: dict[str, FieldValue] = {}
    parts: list[str] = []
    if "depositor" in changes:
        name = cast(str, changes["depositor"])
        if name.strip().lower() == _NO_DEPOSITOR:
            resolved["depositor_person_id"] = None
            parts.append("depositor unassigned")
        else:
            depositor = resolve_person(name, persons)
            resolved["depositor_person_id"] = depositor.id
            parts.append(f"depositor to {depositor.name}")
    if "owner_shares" in changes:
        by_name = cast(dict[str, int], changes["owner_shares"])
        shares = {resolve_person(name, persons): pct for name, pct in by_name.items()}
        resolved["owner_shares"] = {p.id: pct for p, pct in shares.items()} or None
        parts.append(
            "owner shares " + " / ".join(f"{p.name} {pct}" for p, pct in shares.items())
            if shares
            else "owner shares reset to 50/50"
        )
    return resolved, parts


def _row_updates(
    changes: dict[str, object], joint: dict[str, FieldValue]
) -> dict[str, FieldValue]:
    """The changes `validate_bulk_changes` checks against the rows, by the
    use case's field names."""
    updates = dict(joint)
    if "payer_percentage" in changes:
        updates["payer_percentage"] = cast(int, changes["payer_percentage"])
    if "household" in changes:
        updates["household"] = cast(bool, changes["household"])
    return updates


def _bulk_commit(
    ids: list[UUID],
    editor: UUID,
    changes: dict[str, object],
    joint: dict[str, FieldValue],
) -> Commit:
    """Apply the tag and field changes in one unit of work."""
    tag_command: BulkModifyTagsCommand | None = None
    if "tags" in changes:
        tag_info = cast(dict[str, object], changes["tags"])
        tag_command = BulkModifyTagsCommand(
            transaction_ids=ids,
            action=TagAction(cast(str, tag_info["action"])),
            tags=cast(list[str], tag_info["values"]),
            edited_by_person_id=editor,
        )
    fields = {
        **{k: v for k, v in changes.items() if k not in _NOT_FIELDS},
        **joint,
    }
    category = cast(str | None, fields.get("category"))
    field_command = (
        BulkUpdateTransactionsCommand(
            transaction_ids=ids,
            edited_by_person_id=editor,
            household=cast(bool | Unset, fields.get("household", Unset.UNSET)),
            payer_percentage=cast(
                int | Unset, fields.get("payer_percentage", Unset.UNSET)
            ),
            is_excluded=cast(bool | Unset, fields.get("is_excluded", Unset.UNSET)),
            category=category,
            depositor_person_id=cast(
                UUID | Unset | None, fields.get("depositor_person_id", Unset.UNSET)
            ),
            owner_shares=cast(
                Mapping[UUID, int] | Unset | None,
                fields.get("owner_shares", Unset.UNSET),
            ),
        )
        if fields
        else None
    )

    async def apply(uow: UnitOfWorkProtocol) -> int:
        # Tags and fields commit together: an unknown category rolls back the
        # tag change instead of half-applying the confirmed action.
        updated = 0
        if tag_command is not None:
            updated += await apply_bulk_tag_changes(uow, tag_command)
        if field_command is not None:
            if category is not None:
                await _check_category_exists(uow, category)
            result = await apply_bulk_transaction_updates(uow, field_command)
            updated += result.updated_count
        await uow.commit()
        return updated

    async def commit() -> dict[str, object]:
        return {"updated_count": await execute_use_case(apply)}

    return commit


def _bulk_parts(changes: dict[str, object]) -> list[str]:
    """The card's words for each row-field and tag change."""
    parts: list[str] = []
    if "household" in changes:
        parts.append(f"household={'true' if changes['household'] else 'false'}")
    if "payer_percentage" in changes:
        pct = cast(int, changes["payer_percentage"])
        as_validation_error(check_payer_percentage, pct)
        parts.append(f"split to {pct}/{100 - pct}")
    if "is_excluded" in changes:
        parts.append("exclude" if changes["is_excluded"] else "include")
    if "category" in changes:
        parts.append(f"category to {wrap(cast(str, changes['category']))}")
    if "tags" in changes:
        tag_info = cast(dict[str, object], changes["tags"])
        tags = ", ".join(wrap(v) for v in cast(list[str], tag_info["values"]))
        parts.append(f"{tag_info['action']} tags: {tags}")
    return parts


async def handle_bulk_update_transactions(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    raw_ids = cast(list[str], tool_input["transaction_ids"])
    if len(raw_ids) > _MAX_BULK_TRANSACTIONS:
        raise ToolExecutionError(
            f"Maximum 100 transactions per bulk update, got {len(raw_ids)}"
        )

    transaction_ids = [_uuid(tid, "transaction ID") for tid in raw_ids]

    changes = cast(dict[str, object], tool_input.get("changes", {}))
    if not changes:
        raise ToolExecutionError("No changes specified")

    joint_changes, joint_parts = _resolve_joint_changes(changes, ctx.persons)

    # Validate every transaction exists + check finalization in one UoW, and
    # reject what the use case would reject at confirm time.
    async def _validate(uow: UnitOfWorkProtocol) -> None:
        by_id = await _fetch_transactions(uow, transaction_ids)
        await assert_months_open(uow, months_of(by_id.values()))
        validate_bulk_changes(
            _row_updates(changes, joint_changes),
            by_id.values(),
            [p.id for p in ctx.persons],
        )
        if "category" in changes:
            await _check_category_exists(uow, cast(str, changes["category"]))

    await execute_use_case(_validate)

    change_desc = ", ".join(_bulk_parts(changes) + joint_parts) or "no changes"
    count = len(transaction_ids)
    description = (
        f"Update {count} transaction{'s' if count != 1 else ''}: {change_desc}"
    )
    return propose(
        ctx.current_user,
        tool_input,
        description,
        {"count": count, "changes": changes},
        _bulk_commit(transaction_ids, ctx.current_user.id, changes, joint_changes),
        tool="bulk_update_transactions",
    )


def resolve_person(name: str, persons: list[Person]) -> Person:
    """The person matching ``name`` (case-insensitive), or a tool error.

    The single person-by-name rule — chat tool handlers and the MCP
    server's identity resolution both go through it so the matching
    behavior can never drift between surfaces.
    """
    match = next((p for p in persons if p.name.lower() == name.lower()), None)
    if match is None:
        valid = ", ".join(p.name for p in persons) or "(none configured)"
        raise ToolExecutionError(f"Unknown person: {name}. The couple is: {valid}")
    return match


async def handle_delete_budget(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    group_name = cast(str, tool_input["group_name"])
    year = cast(int, tool_input["year"])
    month = cast(int, tool_input["month"])
    scope = _person_scope(tool_input)

    await execute_use_case(assert_months_open, {(year, month)})
    group_id = (await _require_group(group_name)).id

    budgets = await execute_use_case(list_budgets, ctx.current_user.id)
    target_person = person_for_scope(scope, ctx.current_user)
    budget = next(
        (
            b
            for b in budgets
            if b.group_id == group_id
            and (b.year, b.month) == (year, month)
            and b.person_id == target_person
        ),
        None,
    )
    if budget is None:
        raise ToolExecutionError(
            f"No {scope} budget for {group_name} in {month_label(year, month)}"
        )

    description = (
        f"Delete the {group_name} budget of ${_fmt(budget.monthly_amount):,.2f} "
        f"for {month_label(year, month)} ({scope})"
    )
    details: dict[str, object] = {
        "group_name": group_name,
        "current_amount": _fmt(budget.monthly_amount),
        "year": year,
        "month": month,
        "scope": scope,
    }
    # The use case re-checks existence, ownership, and finalization.
    return propose(
        ctx.current_user,
        tool_input,
        description,
        details,
        _runs(delete_budget, budget.id, ctx.current_user.id),
        tool="delete_budget",
    )


async def handle_copy_budgets(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    from_year = cast(int, tool_input["from_year"])
    from_month = cast(int, tool_input["from_month"])
    to_year = cast(int, tool_input["to_year"])
    to_month = cast(int, tool_input["to_month"])
    if (from_year, from_month) == (to_year, to_month):
        raise ToolExecutionError("Source and target month must differ")

    await execute_use_case(assert_months_open, {(to_year, to_month)})

    budgets = await execute_use_case(list_budgets, ctx.current_user.id)
    source = [b for b in budgets if (b.year, b.month) == (from_year, from_month)]
    if not source:
        raise ToolExecutionError(
            f"No budgets found for {month_label(from_year, from_month)}"
        )
    target_keys = {
        (b.group_id, b.person_id)
        for b in budgets
        if (b.year, b.month) == (to_year, to_month)
    }
    to_copy = [b for b in source if (b.group_id, b.person_id) not in target_keys]
    skipped = len(source) - len(to_copy)
    if not to_copy:
        raise ToolExecutionError(
            f"All {len(source)} budgets already exist in "
            f"{month_label(to_year, to_month)} — nothing to copy"
        )
    command = CopyBudgetsCommand(
        source_year=from_year,
        source_month=from_month,
        target_year=to_year,
        target_month=to_month,
        person_id=ctx.current_user.id,
    )

    async def commit() -> dict[str, object]:
        # Recomputed at confirm time: budgets added since propose are skipped,
        # not overwritten, and the target-month lock is re-checked.
        result = await execute_use_case(copy_budgets, command)
        return {
            "copied_count": result.copied_count,
            "skipped_count": result.skipped_count,
        }

    description = (
        f"Copy {len(to_copy)} budget{'s' if len(to_copy) != 1 else ''} from "
        f"{month_label(from_year, from_month)} to {month_label(to_year, to_month)}"
        + (f" ({skipped} already set, skipped)" if skipped else "")
    )
    details: dict[str, object] = {
        "from": f"{from_year}-{from_month:02d}",
        "to": f"{to_year}-{to_month:02d}",
        "copy_count": len(to_copy),
        "skipped_count": skipped,
        "total_amount": _fmt(Decimal(sum(b.monthly_amount for b in to_copy))),
    }
    return propose(
        ctx.current_user,
        tool_input,
        description,
        details,
        commit,
        tool="copy_budgets",
    )


async def _rename_group(uow: UnitOfWorkProtocol, group_id: UUID, name: str) -> None:
    """Rename a category group. Keep its icon and kind as they are now."""
    group = await uow.category_groups.get_by_id(group_id)
    if group is None:
        raise ValidationError("Category group no longer exists")
    await update_category_group(
        uow,
        UpdateCategoryGroupCommand(
            id=group_id, name=name, icon=group.icon, kind=group.kind
        ),
    )


async def handle_manage_category_group(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    action = cast(str, tool_input["action"])
    name = cast(str, tool_input["name"])
    if not name.strip():
        raise ToolExecutionError("Group name must not be empty")

    groups = await execute_use_case(list_category_groups)
    details: dict[str, object] = {"action": action, "name": name}
    commit: Commit
    if action == "create":
        if _find_group_in(groups, name) is not None:
            raise ToolExecutionError(f"Category group '{name}' already exists")
        command = CreateCategoryGroupCommand(name=name)

        async def create() -> dict[str, object]:
            group = await execute_use_case(create_category_group, command)
            return {"group_id": str(group.id)}

        commit = create
        description = f"Create category group '{name}'"
    elif action == "rename":
        new_name = cast(str | None, tool_input.get("new_name"))
        if not new_name or not new_name.strip():
            raise ToolExecutionError("new_name is required for rename")
        group_id = _require_group_in(groups, name).id
        if _find_group_in(groups, new_name) is not None:
            raise ToolExecutionError(f"Category group '{new_name}' already exists")
        commit = _runs(_rename_group, group_id, new_name)
        description = f"Rename category group '{name}' to '{new_name}'"
        details["new_name"] = new_name
    elif action == "delete":
        group_id = _require_group_in(groups, name).id
        category_count = next(
            len(item.categories) for item in groups if item.group.id == group_id
        )
        move_to_name = cast(str | None, tool_input.get("move_categories_to"))
        move_to_id: UUID | None = None
        if move_to_name:
            move_to_id = _require_group_in(groups, move_to_name).id
            if move_to_id == group_id:
                raise ToolExecutionError(
                    "Cannot move categories to the group being deleted"
                )
            fate = f"move to {move_to_name}"
        else:
            fate = "become unmapped"
        commit = _runs(delete_category_group, group_id, move_to_id)
        description = (
            f"Delete category group '{name}' — its {category_count} "
            f"categor{'ies' if category_count != 1 else 'y'} {fate}; "
            "its budgets are deleted"
        )
        details.update({
            "category_count": category_count,
            "categories_fate": fate,
            "move_categories_to": move_to_name,
        })
    else:
        raise ToolExecutionError(f"Unknown action: {action}")

    return propose(
        ctx.current_user,
        tool_input,
        description,
        details,
        commit,
        tool="manage_category_group",
    )


async def handle_map_categories(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    raw_mappings = cast(list[dict[str, object]], tool_input.get("mappings") or [])
    if not raw_mappings:
        raise ToolExecutionError("No mappings specified")
    if len(raw_mappings) > _MAX_BULK_TRANSACTIONS:
        raise ToolExecutionError(f"Maximum {_MAX_BULK_TRANSACTIONS} mappings per call")

    groups = await execute_use_case(list_category_groups)
    entries = [
        MappingEntry(
            category=cast(str, entry["category"]),
            group_id=_require_group_in(groups, cast(str, entry["group_name"])).id,
        )
        for entry in raw_mappings
    ]
    names = {item.group.id: item.group.name for item in groups}
    resolved: list[dict[str, object]] = [
        {"category": UserData(e.category), "group_name": names[e.group_id]}
        for e in entries
    ]

    async def commit() -> dict[str, object]:
        # The use case re-validates every group id at confirm time.
        return {"updated_count": await execute_use_case(bulk_update_mappings, entries)}

    count = len(resolved)
    description = (
        f"Map {count} categor{'ies' if count != 1 else 'y'} to "
        f"{'their groups' if count != 1 else cast(str, resolved[0]['group_name'])}"
    )
    details: dict[str, object] = {"mappings": resolved, "count": count}
    return propose(
        ctx.current_user,
        tool_input,
        description,
        details,
        commit,
        tool="map_categories",
    )


async def handle_set_category_personal(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    category = cast(str, tool_input["category"])
    include_personal = cast(bool, tool_input["include_personal"])

    async def _query(uow: UnitOfWorkProtocol) -> bool:
        existing = await uow.categories.get_by_name(category)
        if existing is None:
            raise ToolExecutionError(f"Unknown category: {category}")
        return existing.include_personal

    current = await execute_use_case(_query)
    if current == include_personal:
        raise ToolExecutionError(
            f"'{category}' already has include_personal={include_personal}"
        )

    verb = "count" if include_personal else "stop counting"
    description = (
        f"{verb.capitalize()} personal spending in '{wrap(category)}' "
        "toward its group's budget"
    )
    details: dict[str, object] = {
        "category": UserData(category),
        "current": current,
        "new": include_personal,
    }
    # A NotFoundError from the use case guards a category deleted meanwhile.
    return propose(
        ctx.current_user,
        tool_input,
        description,
        details,
        _runs(update_category, category, include_personal),
        tool="set_category_personal",
    )


async def handle_finalize_period(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    year = cast(int, tool_input["year"])
    month = cast(int, tool_input["month"])
    notes = cast(str, tool_input.get("notes", ""))

    # Reuse the settle-up snapshot: it carries both the current lock state
    # and the advisory warnings the app shows before finalizing.
    command = GetSettleUpDataCommand(year=year, month=month)
    data: GetSettleUpDataResult = await execute_use_case(get_settle_up_data, command)
    if data.is_finalized:
        raise ToolExecutionError(f"{month_label(year, month)} is already finalized")
    finalize = FinalizePeriodCommand(year=year, month=month, notes=notes)

    async def commit() -> dict[str, object]:
        # Raises if the period was finalized between propose and confirm.
        period = await execute_use_case(finalize_period, finalize)
        finalized_at = period.finalized_at
        return {"finalized_at": finalized_at.isoformat() if finalized_at else None}

    description = f"Finalize {month_label(year, month)} (lock the month)"
    details: dict[str, object] = {
        "year": year,
        "month": month,
        "notes": notes,
        # Advisory, not blocking — matching the app's finalize dialog.
        "warnings": data.finalization_warnings,
        "transaction_count": data.transaction_count,
    }
    return propose(
        ctx.current_user,
        tool_input,
        description,
        details,
        commit,
        tool="finalize_period",
    )


async def handle_unfinalize_period(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    year = cast(int, tool_input["year"])
    month = cast(int, tool_input["month"])

    is_finalized, _ = await execute_use_case(load_period_status, year, month)
    if not is_finalized:
        raise ToolExecutionError(f"{month_label(year, month)} is not finalized")

    description = f"Unlock {month_label(year, month)} for editing"
    details: dict[str, object] = {"year": year, "month": month}
    # Raises if the period is no longer finalized.
    return propose(
        ctx.current_user,
        tool_input,
        description,
        details,
        _runs(unfinalize_period, UnfinalizePeriodCommand(year=year, month=month)),
        tool="unfinalize_period",
    )


async def _direction_from_linked_legs(
    linked_uuids: list[UUID],
    persons: list[Person],
    default: tuple[Person, Person],
) -> tuple[Person, Person]:
    """Resolve a settlement card's (from, to) from its linked legs.

    The legs are the authority on direction — the user confirms the true
    sender and recipient, not the model's guess. Also the propose-time
    existence check: a typo'd ID fails before the card. The use case
    re-derives at confirm time.
    """

    legs_by_id = await execute_use_case(_fetch_transactions, linked_uuids)
    derived_from, derived_to = derive_direction_from_legs(
        legs_by_id.values(), [p.id for p in persons]
    )
    persons_by_id = {p.id: p for p in persons}
    return (
        persons_by_id.get(derived_from, default[0]),
        persons_by_id.get(derived_to, default[1]),
    )


async def handle_record_settlement(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    from_person = resolve_person(cast(str, tool_input["from_person"]), ctx.persons)
    to_person = resolve_person(cast(str, tool_input["to_person"]), ctx.persons)
    if from_person.id == to_person.id:
        raise ToolExecutionError("from_person and to_person must differ")

    amount = as_validation_error(
        assert_positive_decimal, Decimal(str(tool_input["amount"]))
    )
    covered_months = _parse_covered_months(tool_input)

    linked_uuids = [
        _uuid(tid, "transaction ID")
        for tid in cast(list[object], tool_input.get("linked_transaction_ids") or [])
    ]

    if linked_uuids:
        from_person, to_person = await _direction_from_linked_legs(
            linked_uuids, ctx.persons, default=(from_person, to_person)
        )

    method = cast(str, tool_input.get("method", ""))
    notes = cast(str, tool_input.get("notes", ""))
    command = RecordSettlementCommand(
        amount=amount,
        from_person_id=from_person.id,
        to_person_id=to_person.id,
        method=method,
        notes=notes,
        linked_transaction_ids=linked_uuids,
        covered_months=covered_months,
    )

    async def commit() -> dict[str, object]:
        # The use case re-validates persons, linked transactions (existence,
        # not-already-linked, same-payer), and month locks for linked months.
        result = await execute_use_case(record_settlement, command)
        return {
            "settlement_id": str(result.settlement.id),
            "warnings": result.warnings,
        }

    coverage_note = (
        " covering " + ", ".join(starmap(month_label, covered_months))
        if covered_months
        else ""
    )
    count = len(linked_uuids)
    linked_note = (
        f", linking {count} transaction{'s' if count != 1 else ''}" if count else ""
    )
    description = (
        f"Record ${amount:,.2f} from {from_person.name} to {to_person.name}"
        + (f" via {method}" if method else "")
        + coverage_note
        + linked_note
    )
    details: dict[str, object] = {
        "amount": _fmt(amount),
        "from": from_person.name,
        "to": to_person.name,
        "method": method or None,
        "notes": UserData(notes) if notes else None,
        "covered_months": [{"year": y, "month": m} for y, m in covered_months],
        "linked_transaction_count": count,
    }
    return propose(
        ctx.current_user,
        tool_input,
        description,
        details,
        commit,
        tool="record_settlement",
    )


async def handle_waive_settlement(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    ledger = await execute_use_case(_load_ledger)
    if ledger.outstanding is None:
        raise ToolExecutionError("Balance is already settled — nothing to waive")

    outstanding = ledger.outstanding
    from_name = _person_name(outstanding.from_person_id, ctx.persons)
    to_name = _person_name(outstanding.to_person_id, ctx.persons)
    notes = cast(str, tool_input.get("notes", ""))
    span = _span_dict(ledger.span)
    command = RecordWaivedSettlementCommand(
        from_person_id=outstanding.from_person_id,
        to_person_id=outstanding.to_person_id,
        notes=notes,
    )

    async def commit() -> dict[str, object]:
        # The use case recomputes the ledger: a balance that settled or flipped
        # direction between propose and confirm is rejected, not double-waived.
        result = await execute_use_case(record_waived_settlement, command)
        return {
            "settlement_id": str(result.settlement.id),
            "waived_amount": float(result.settlement.amount),
            "warnings": result.warnings,
        }

    description = (
        f"Waive the outstanding balance of ${outstanding.amount:,.2f} "
        f"that {from_name} owes {to_name}"
    )
    details: dict[str, object] = {
        "amount": _fmt(outstanding.amount),
        "from": from_name,
        "to": to_name,
        "covers": f"{span['start']} to {span['end']}" if span else None,
        "notes": UserData(notes) if notes else None,
    }
    return propose(
        ctx.current_user,
        tool_input,
        description,
        details,
        commit,
        tool="waive_settlement",
    )


async def handle_delete_settlement(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    settlement_id = _uuid(tool_input["settlement_id"], "settlement ID")

    async def _fetch(uow: UnitOfWorkProtocol) -> dict[str, object]:
        settlement = await uow.settlements.get_by_id(settlement_id)
        if settlement is None:
            raise ToolExecutionError(
                f"Settlement {settlement_id} not found — use "
                "get_settlement_activity to list recorded settlements"
            )
        links = await uow.settlement_transaction_links.get_by_settlement_ids([
            settlement_id
        ])
        return {
            "amount": _fmt(settlement.amount),
            "from": _person_name(settlement.from_person_id, ctx.persons),
            "to": _person_name(settlement.to_person_id, ctx.persons),
            "settled_at": settlement.settled_at.date().isoformat(),
            "is_waived": settlement.is_waived,
            "linked_transaction_count": len(links),
        }

    info = await execute_use_case(_fetch)

    kind = "waived settlement" if info["is_waived"] else "settlement"
    description = (
        f"Delete the ${cast(float, info['amount']):,.2f} {kind} from "
        f"{info['from']} to {info['to']} recorded {info['settled_at']}"
    )
    # The use case re-checks existence and the month locks of linked rows.
    return propose(
        ctx.current_user,
        tool_input,
        description,
        info,
        _runs(delete_settlement, settlement_id),
        tool="delete_settlement",
    )


async def handle_link_settlement_transaction(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    transaction_id = _uuid(tool_input["transaction_id"], "transaction ID")
    raw_settlement = tool_input.get("settlement_id")
    settlement_id = _uuid(raw_settlement, "settlement ID") if raw_settlement else None

    async def _fetch(uow: UnitOfWorkProtocol) -> dict[str, object]:
        tx = await uow.transactions.get_by_id(transaction_id)
        if tx is None:
            raise ToolExecutionError(f"Transaction {transaction_id} not found")
        if tx.is_settlement:
            # Errors reach the model via str(e) — wrap DB-sourced values.
            raise ToolExecutionError(
                f"{wrap(tx.merchant)} ({tx.date.isoformat()}) is already "
                "marked as a settlement transfer"
            )
        await assert_months_open(uow, {month_of(tx.date)})
        if settlement_id is not None:
            settlement = await uow.settlements.get_by_id(settlement_id)
            if settlement is None:
                raise ToolExecutionError(f"Settlement {settlement_id} not found")
        return {
            "merchant": UserData(tx.merchant),
            "date": tx.date.isoformat(),
            "amount": _fmt(tx.amount),
            "payer": _person_name(tx.payer_person_id, ctx.persons),
        }

    info = await execute_use_case(_fetch)

    link_note = " and link it to the recorded settlement" if settlement_id else ""
    description = (
        f"Mark {wrap(cast(str, info['merchant']))} ({info['date']}, "
        f"${abs(cast(float, info['amount'])):,.2f}) as a settlement "
        f"transfer{link_note}"
    )
    # The use case re-checks existence, not-already-linked, and the month lock.
    return propose(
        ctx.current_user,
        tool_input,
        description,
        info,
        _runs(mark_transaction_as_settlement, transaction_id, settlement_id),
        tool="link_settlement_transaction",
    )


async def handle_unlink_settlement_transaction(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    settlement_id = _uuid(tool_input["settlement_id"], "settlement ID")
    transaction_id = _uuid(tool_input["transaction_id"], "transaction ID")

    async def _fetch(uow: UnitOfWorkProtocol) -> dict[str, object]:
        settlement = await uow.settlements.get_by_id(settlement_id)
        if settlement is None:
            raise ToolExecutionError(f"Settlement {settlement_id} not found")
        tx = await uow.transactions.get_by_id(transaction_id)
        if tx is None:
            raise ToolExecutionError(f"Transaction {transaction_id} not found")
        links = await uow.settlement_transaction_links.get_by_transaction_id(
            transaction_id
        )
        if not any(link.settlement_id == settlement_id for link in links):
            raise ToolExecutionError(
                f"{wrap(tx.merchant)} ({tx.date.isoformat()}) is not linked "
                "to that settlement — get_settlement_activity lists the links"
            )
        await assert_months_open(uow, {month_of(tx.date)})
        return {
            "merchant": UserData(tx.merchant),
            "date": tx.date.isoformat(),
            "amount": _fmt(tx.amount),
        }

    info = await execute_use_case(_fetch)

    async def commit() -> dict[str, object]:
        if not await execute_use_case(
            unlink_settlement_transaction, settlement_id, transaction_id
        ):
            # The link went between propose and confirm: report it rather
            # than pretend the confirmation changed anything.
            raise ValidationError("That transaction is no longer linked")
        return {}

    description = (
        f"Unlink {wrap(cast(str, info['merchant']))} ({info['date']}) from "
        "the settlement — it re-enters settlement math"
    )
    return propose(
        ctx.current_user,
        tool_input,
        description,
        info,
        commit,
        tool="unlink_settlement_transaction",
    )


async def handle_manage_settlement_merchant(
    tool_input: dict[str, object],
    ctx: ToolContext,
) -> dict[str, object]:
    action = cast(str, tool_input["action"])
    name = cast(str, tool_input["name"])
    if not name.strip():
        raise ToolExecutionError("Merchant name must not be empty")

    merchants = await execute_use_case(list_settlement_merchants)
    existing = next((m for m in merchants if m.name.lower() == name.lower()), None)

    details: dict[str, object] = {"action": action, "name": UserData(name)}
    commit: Commit
    if action == "add":
        pattern = cast(str | None, tool_input.get("pattern"))
        if not pattern or len(pattern) < _MIN_MERCHANT_PATTERN:
            raise ToolExecutionError("pattern is required for add (min 2 characters)")
        if existing is not None:
            raise ToolExecutionError(
                f"Settlement merchant '{wrap(existing.name)}' already exists"
            )
        command = CreateSettlementMerchantCommand(name=name, merchant_pattern=pattern)

        async def create() -> dict[str, object]:
            merchant = await execute_use_case(create_settlement_merchant, command)
            return {"merchant_id": str(merchant.id)}

        commit = create
        description = (
            f"Add settlement merchant '{wrap(name)}' matching merchants "
            f"containing '{wrap(pattern)}'"
        )
        details["pattern"] = UserData(pattern)
    elif action == "remove":
        if existing is None:
            valid = ", ".join(wrap(m.name) for m in merchants) or "(none)"
            raise ToolExecutionError(
                f"Unknown settlement merchant: {name}. Configured: {valid}"
            )
        commit = _runs(delete_settlement_merchant, existing.id)
        description = (
            f"Remove settlement merchant '{wrap(existing.name)}' "
            f"(pattern '{wrap(existing.merchant_pattern)}')"
        )
        details["pattern"] = UserData(existing.merchant_pattern)
    else:
        raise ToolExecutionError(f"Unknown action: {action}")

    return propose(
        ctx.current_user,
        tool_input,
        description,
        details,
        commit,
        tool="manage_settlement_merchant",
    )
