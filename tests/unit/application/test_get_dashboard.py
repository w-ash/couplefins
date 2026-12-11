from datetime import UTC, date, datetime
from decimal import Decimal

from src.application.use_cases.dashboard import (
    BudgetAlert,
    GetDashboardCommand,
    PersonalMonthHistoryEntry,
    _resolve_active_month,
    get_dashboard,
)
from src.application.use_cases.settlements import (
    RecordWaivedSettlementCommand,
    record_waived_settlement,
)
from src.domain.reconciliation import filter_split_transactions
from tests.fixtures.factories import (
    ALICE,
    BOB,
    make_category,
    make_category_group,
    make_category_group_budget,
    make_reconciliation_period,
    make_settlement,
    make_settlement_portion,
    make_transaction,
    make_upload,
)
from tests.fixtures.mocks import make_mock_uow, set_passthrough_save


def _set_settlements(uow, *entries):
    """Install settlements plus one full-amount portion per (year, month)."""
    uow.settlements.get_all.return_value = [s for s, _, _ in entries]
    uow.settlement_portions.get_all.return_value = [
        make_settlement_portion(
            settlement_id=s.id, year=year, month=month, amount=s.amount
        )
        for s, year, month in entries
    ]


def _make_command(
    year: int = 2026,
    month: int | None = 3,
) -> GetDashboardCommand:
    return GetDashboardCommand(year=year, month=month)


async def test_happy_path_current_month() -> None:
    group = make_category_group(name="Food & Dining")
    category = make_category(name="Dining Out", group_id=group.id)

    txs = [
        make_transaction(
            date=date(2026, 3, 10),
            category="Dining Out",
            amount=Decimal("-100.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
    ]
    uow = make_mock_uow(
        persons=[ALICE, BOB], groups=[group], categories=[category], transactions=txs
    )
    uow.uploads.get_by_person_ids_with_transactions_in_date_range.return_value = [
        make_upload(person_id=ALICE.id),
        make_upload(person_id=BOB.id),
    ]

    result = await get_dashboard(uow, _make_command())

    assert result.current_month.start_date == date(2026, 3, 1)
    assert result.current_month.end_date == date(2026, 3, 31)
    assert result.current_month.total_household_spending == Decimal("100.00")
    assert result.current_month.transaction_count == 1
    assert all(s.has_uploaded for s in result.upload_statuses)


async def test_empty_month_zeroed_summary() -> None:

    uow = make_mock_uow(persons=[ALICE, BOB], transactions=[])

    result = await get_dashboard(uow, _make_command())

    assert result.current_month.transaction_count == 0
    assert result.current_month.total_household_spending == Decimal(0)
    assert result.household_spending_ytd == Decimal(0)
    assert result.month_history == []


async def test_multi_month_history() -> None:

    txs = [
        make_transaction(
            date=date(2026, 1, 15),
            amount=Decimal("-60.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
        make_transaction(
            date=date(2026, 2, 10),
            amount=Decimal("-80.00"),
            payer_person_id=BOB.id,
            payer_percentage=50,
        ),
        make_transaction(
            date=date(2026, 3, 5),
            amount=Decimal("-100.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
    ]
    uow = make_mock_uow(persons=[ALICE, BOB], transactions=txs)

    result = await get_dashboard(uow, _make_command())

    assert len(result.month_history) == 3
    # Sorted newest first
    assert result.month_history[0].month == 3
    assert result.month_history[1].month == 2
    assert result.month_history[2].month == 1
    # Each month has correct spending
    assert result.month_history[0].total_household_spending == Decimal("100.00")
    assert result.month_history[1].total_household_spending == Decimal("80.00")
    assert result.month_history[2].total_household_spending == Decimal("60.00")


async def test_now_card_and_month_history_household_spending_agree() -> None:
    """A household no-split row (pct=100, e.g. concert tickets bought
    separately) plus a split row: the now-card's household_spending_month
    and the Month History figure for that same month must be one number,
    not two different 'household spending' metrics on the same page."""

    txs = [
        make_transaction(
            date=date(2026, 3, 5),
            amount=Decimal("-60.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
            household=True,
        ),
        # Household, no split — e.g. concert tickets bought separately for a
        # show attended together. Dropped by reconcile()'s split-only total,
        # but it's still household spending.
        make_transaction(
            date=date(2026, 3, 12),
            amount=Decimal("-40.00"),
            payer_person_id=ALICE.id,
            payer_percentage=100,
            household=True,
        ),
    ]
    uow = make_mock_uow(persons=[ALICE, BOB], transactions=txs)

    result = await get_dashboard(uow, _make_command())

    march_history = next(m for m in result.month_history if m.month == 3)
    assert result.household_spending_month == Decimal("100.00")
    assert march_history.total_household_spending == result.household_spending_month


async def test_month_with_only_spotted_rows_appears_in_history() -> None:
    """A month whose only activity is non-household split rows still shows
    in month history with its settlement balance."""

    txs = [
        make_transaction(
            date=date(2026, 2, 10),
            amount=Decimal("-40.00"),
            payer_person_id=ALICE.id,
            payer_percentage=0,
            household=False,
            tags=("bob",),
        ),
    ]
    uow = make_mock_uow(persons=[ALICE, BOB], transactions=txs)

    result = await get_dashboard(uow, _make_command())

    assert len(result.month_history) == 1
    feb = result.month_history[0]
    assert feb.month == 2
    assert feb.total_household_spending == Decimal(0)
    assert feb.settlement_amount == Decimal("40.00")
    assert feb.settlement_from_person_id == BOB.id
    assert feb.settlement_to_person_id == ALICE.id
    assert feb.settlement_status != "settled"


async def test_ytd_aggregates_across_months() -> None:

    txs = [
        make_transaction(
            date=date(2026, 1, 15),
            amount=Decimal("-100.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
        make_transaction(
            date=date(2026, 2, 10),
            amount=Decimal("-60.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
        make_transaction(
            date=date(2026, 3, 5),
            amount=Decimal("-40.00"),
            payer_person_id=BOB.id,
            payer_percentage=50,
        ),
    ]
    uow = make_mock_uow(persons=[ALICE, BOB], transactions=txs)

    result = await get_dashboard(uow, _make_command())

    # YTD = $100 + $60 + $40 = $200
    assert result.household_spending_ytd == Decimal("200.00")
    # YTD settlement: Alice paid $160, Bob paid $40. Each share = $100.
    # Alice overpaid by $60 → Bob owes Alice $60; nothing is paid yet.
    assert result.ytd_net_settlement is not None
    assert result.ytd_net_settlement.amount == Decimal("60.00")
    assert result.ytd_net_settlement.from_person_id == BOB.id
    assert result.ytd_net_settlement.to_person_id == ALICE.id


async def test_ytd_excludes_future_months() -> None:

    txs = [
        make_transaction(
            date=date(2026, 1, 15),
            amount=Decimal("-100.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
        # April is after March (the requested month)
        make_transaction(
            date=date(2026, 4, 10),
            amount=Decimal("-200.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
    ]
    uow = make_mock_uow(persons=[ALICE, BOB], transactions=txs)

    result = await get_dashboard(uow, _make_command())

    # YTD should only include January, not April
    assert result.household_spending_ytd == Decimal("100.00")
    # Current month (March) should be empty
    assert result.current_month.transaction_count == 0


async def test_settlement_history_entries() -> None:

    txs = [
        make_transaction(
            date=date(2026, 1, 15),
            amount=Decimal("-100.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
    ]
    uow = make_mock_uow(persons=[ALICE, BOB], transactions=txs)

    result = await get_dashboard(uow, _make_command())

    jan_entry = result.month_history[-1]
    assert jan_entry.month == 1
    assert jan_entry.settlement_amount == Decimal("50.00")
    assert jan_entry.settlement_from_person_id == BOB.id
    assert jan_entry.settlement_to_person_id == ALICE.id


async def test_personal_household_share_nets_refund() -> None:
    """A refund on a household split must reduce the personal share, not
    inflate it — mirrors the sign-aware fix in _compute_personal_spending."""
    uow = make_mock_uow(persons=[ALICE, BOB])

    txs = [
        make_transaction(
            date=date(2026, 3, 10),
            amount=Decimal("-200.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
            household=True,
        ),
        make_transaction(
            date=date(2026, 3, 12),
            amount=Decimal("60.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
            household=True,
        ),
    ]
    uow.transactions.get_by_year.return_value = txs
    uow.transactions.get_settlement_relevant_by_date_range.return_value = (
        filter_split_transactions(txs)
    )
    uow.category_group_budgets.get_by_year.return_value = []

    command = GetDashboardCommand(
        year=2026, month=3, scope="personal", person_id=ALICE.id
    )
    result = await get_dashboard(uow, command)

    # Alice's share: $100 expense share - $30 refund share = $70
    assert result.personal.household_share_month == Decimal("70.00")


# ─── Active month resolution ───


def test_resolve_active_month_picks_latest_unfinalized() -> None:
    by_month: dict[int, list] = {1: [], 2: [], 3: []}
    finalized = {1, 2}
    assert _resolve_active_month(by_month, finalized, fallback_month=4) == 3


def test_resolve_active_month_falls_back_to_latest_when_all_finalized() -> None:
    by_month: dict[int, list] = {1: [], 2: [], 3: []}
    finalized = {1, 2, 3}
    assert _resolve_active_month(by_month, finalized, fallback_month=4) == 3


def test_resolve_active_month_falls_back_to_current_when_no_txs() -> None:
    assert _resolve_active_month({}, set(), fallback_month=4) == 4


async def test_auto_month_picks_latest_unfinalized_with_txs() -> None:
    """The 'getting started' case: data exists but no reconciliations yet."""

    txs = [
        make_transaction(
            date=date(2026, 2, 10),
            amount=Decimal("-80.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
        make_transaction(
            date=date(2026, 3, 5),
            amount=Decimal("-100.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
    ]
    uow = make_mock_uow(persons=[ALICE, BOB], transactions=txs)

    # No explicit month → auto-detect
    result = await get_dashboard(uow, _make_command(month=None))

    # Should pick March (latest unfinalized with txs)
    assert result.current_month.start_date == date(2026, 3, 1)
    assert result.current_month.total_household_spending == Decimal("100.00")


async def test_auto_month_skips_finalized_months() -> None:

    txs = [
        make_transaction(
            date=date(2026, 2, 10),
            amount=Decimal("-80.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
        make_transaction(
            date=date(2026, 3, 5),
            amount=Decimal("-100.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
    ]
    uow = make_mock_uow(persons=[ALICE, BOB], transactions=txs)
    # March is finalized
    uow.reconciliation_periods.get_by_year.return_value = [
        make_reconciliation_period(year=2026, month=3, is_finalized=True),
    ]

    result = await get_dashboard(uow, _make_command(month=None))

    # Should pick February (latest unfinalized with txs)
    assert result.current_month.start_date == date(2026, 2, 1)
    assert result.current_month.total_household_spending == Decimal("80.00")


# ─── Settlement status ───


async def test_month_with_full_settlement_is_settled() -> None:

    txs = [
        make_transaction(
            date=date(2026, 1, 15),
            amount=Decimal("-100.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
    ]
    uow = make_mock_uow(persons=[ALICE, BOB], transactions=txs)

    settled_at = datetime(2026, 2, 1, 12, 0, tzinfo=UTC)
    _set_settlements(
        uow,
        (
            make_settlement(
                amount=Decimal("50.00"),
                from_person_id=BOB.id,
                to_person_id=ALICE.id,
                settled_at=settled_at,
            ),
            2026,
            1,
        ),
    )

    result = await get_dashboard(uow, _make_command())

    jan = result.month_history[-1]
    assert jan.settlement_status == "settled"
    assert jan.settled_at == settled_at


async def test_month_with_partial_settlement_is_not_settled() -> None:

    txs = [
        make_transaction(
            date=date(2026, 1, 15),
            amount=Decimal("-100.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
    ]
    uow = make_mock_uow(persons=[ALICE, BOB], transactions=txs)

    partial_at = datetime(2026, 2, 1, 12, 0, tzinfo=UTC)
    _set_settlements(
        uow,
        (
            make_settlement(
                amount=Decimal("30.00"),
                from_person_id=BOB.id,
                to_person_id=ALICE.id,
                settled_at=partial_at,
            ),
            2026,
            1,
        ),
    )

    result = await get_dashboard(uow, _make_command())

    jan = result.month_history[-1]
    assert jan.settlement_status != "settled"
    assert jan.settlement_status == "partially_settled"
    # Gross amount, not the net remainder — status carries the nuance.
    assert jan.settlement_amount == Decimal("50.00")
    # The partial payment covered part of the month — it shows as the
    # month's latest payment activity.
    assert jan.settled_at == partial_at


async def test_multiple_settlements_summing_to_full() -> None:

    txs = [
        make_transaction(
            date=date(2026, 1, 15),
            amount=Decimal("-200.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
    ]
    uow = make_mock_uow(persons=[ALICE, BOB], transactions=txs)

    earlier = datetime(2026, 2, 1, 10, 0, tzinfo=UTC)
    later = datetime(2026, 2, 5, 14, 0, tzinfo=UTC)
    _set_settlements(
        uow,
        (
            make_settlement(
                amount=Decimal("60.00"),
                from_person_id=BOB.id,
                to_person_id=ALICE.id,
                settled_at=earlier,
            ),
            2026,
            1,
        ),
        (
            make_settlement(
                amount=Decimal("40.00"),
                from_person_id=BOB.id,
                to_person_id=ALICE.id,
                settled_at=later,
            ),
            2026,
            1,
        ),
    )

    result = await get_dashboard(uow, _make_command())

    jan = result.month_history[-1]
    assert jan.settlement_status == "settled"
    assert jan.settled_at == later


async def test_waived_settlement_counts_as_settled() -> None:
    """The waiver must be built via record_waived_settlement rather than
    a hand-fabricated Settlement — a fabricated amount previously masked the
    v1.7.0 waiver no-op (the use case computing $0 and writing nothing)."""
    txs = [
        make_transaction(
            date=date(2026, 1, 15),
            amount=Decimal("-10.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
    ]
    uow = make_mock_uow(persons=[ALICE, BOB], transactions=txs)
    set_passthrough_save(uow)

    waive_result = await record_waived_settlement(
        uow, RecordWaivedSettlementCommand(from_person_id=BOB.id, to_person_id=ALICE.id)
    )
    # Bob owes Alice 50% of $10 — the use case derives this from the same
    # transactions the dashboard reads, so it can't drift from a real write.
    assert waive_result.settlement.amount == Decimal("5.00")

    uow.settlements.get_all.return_value = [waive_result.settlement]
    # The waiver's portions were planned and saved at record time.
    uow.settlement_portions.get_all.return_value = (
        uow.settlement_portions.save_batch.call_args.args[0]
    )

    result = await get_dashboard(uow, _make_command())

    jan = result.month_history[-1]
    assert jan.settlement_status == "settled"


async def test_ytd_total_settled_accumulates_across_months() -> None:

    txs = [
        make_transaction(
            date=date(2026, 1, 15),
            amount=Decimal("-100.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
        make_transaction(
            date=date(2026, 2, 10),
            amount=Decimal("-80.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
    ]
    uow = make_mock_uow(persons=[ALICE, BOB], transactions=txs)

    _set_settlements(
        uow,
        (
            make_settlement(
                amount=Decimal("50.00"),
                from_person_id=BOB.id,
                to_person_id=ALICE.id,
                settled_at=datetime(2026, 2, 1, tzinfo=UTC),
            ),
            2026,
            1,
        ),
        (
            make_settlement(
                amount=Decimal("40.00"),
                from_person_id=BOB.id,
                to_person_id=ALICE.id,
                settled_at=datetime(2026, 3, 1, tzinfo=UTC),
            ),
            2026,
            2,
        ),
    )

    result = await get_dashboard(uow, _make_command())

    assert result.ytd_total_settled == Decimal("90.00")


async def test_ytd_total_settled_scoped_by_settled_at_year() -> None:
    """Annotation-independent: everything paid during the viewed year counts,
    including un-annotated payments; other years' payments do not."""

    txs = [
        make_transaction(
            date=date(2026, 1, 15),
            amount=Decimal("-100.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
    ]
    uow = make_mock_uow(persons=[ALICE, BOB], transactions=txs)

    uow.settlements.get_all.return_value = [
        make_settlement(
            amount=Decimal("50.00"),
            from_person_id=BOB.id,
            to_person_id=ALICE.id,
            settled_at=datetime(2026, 2, 1, tzinfo=UTC),
        ),
        # No portions — falls back to its settled_at month; paid during
        # 2026, still counts.
        make_settlement(
            amount=Decimal("80.00"),
            from_person_id=BOB.id,
            to_person_id=ALICE.id,
            settled_at=datetime(2026, 4, 12, tzinfo=UTC),
        ),
        # Paid in a different year — excluded.
        make_settlement(
            amount=Decimal("999.00"),
            from_person_id=BOB.id,
            to_person_id=ALICE.id,
            settled_at=datetime(2025, 12, 31, tzinfo=UTC),
        ),
    ]

    result = await get_dashboard(uow, _make_command())

    assert result.ytd_total_settled == Decimal("130.00")


async def test_portion_decides_the_month_not_settled_at() -> None:
    """A March payment whose portion covers January settles January."""

    txs = [
        make_transaction(
            date=date(2026, 1, 15),
            amount=Decimal("-100.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
    ]
    uow = make_mock_uow(persons=[ALICE, BOB], transactions=txs)

    settled_at = datetime(2026, 3, 1, 9, 0, tzinfo=UTC)
    _set_settlements(
        uow,
        (
            make_settlement(
                amount=Decimal("50.00"),
                from_person_id=BOB.id,
                to_person_id=ALICE.id,
                settled_at=settled_at,
            ),
            2026,
            1,
        ),
    )

    result = await get_dashboard(uow, _make_command())

    jan = result.month_history[-1]
    assert jan.settlement_status == "settled"
    assert jan.settled_at == settled_at
    assert result.ytd_net_settlement is None
    assert result.outstanding_balance is None
    assert result.outstanding_span is None
    assert result.settlement_year.year == 2026
    assert result.settlement_year.balance is None


async def test_zero_balance_month_is_trivially_settled() -> None:

    # Both pay equally → settlement amount = 0
    txs = [
        make_transaction(
            date=date(2026, 1, 15),
            amount=Decimal("-100.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
        make_transaction(
            date=date(2026, 1, 20),
            amount=Decimal("-100.00"),
            payer_person_id=BOB.id,
            payer_percentage=50,
        ),
    ]
    uow = make_mock_uow(persons=[ALICE, BOB], transactions=txs)

    result = await get_dashboard(uow, _make_command())

    jan = result.month_history[-1]
    assert jan.settlement_amount == Decimal(0)
    assert jan.settlement_status == "settled"
    assert jan.settled_at is None


async def test_month_paid_past_charges_swings_direction() -> None:
    """A month paid past its charges simply shows its balance the other
    way — the normal state, not a special case."""

    txs = [
        make_transaction(
            date=date(2026, 1, 15),
            amount=Decimal("-100.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
    ]
    uow = make_mock_uow(persons=[ALICE, BOB], transactions=txs)

    # Bob owes Alice $50, but pays $200 covering January.
    _set_settlements(
        uow,
        (
            make_settlement(
                amount=Decimal("200.00"),
                from_person_id=BOB.id,
                to_person_id=ALICE.id,
                settled_at=datetime(2026, 2, 1, tzinfo=UTC),
            ),
            2026,
            1,
        ),
    )

    result = await get_dashboard(uow, _make_command())

    # Month history: gross charge, balance swung the other way.
    jan = result.month_history[-1]
    assert jan.settlement_status != "settled"
    assert jan.settlement_status == "partially_settled"
    assert jan.settlement_amount == Decimal("50.00")
    assert jan.settlement_remaining == Decimal("150.00")
    # Direction follows the swung balance: Alice now owes Bob.
    assert jan.settlement_from_person_id == ALICE.id
    assert jan.settlement_to_person_id == BOB.id

    # The swing rides through the year-to-date net and the balance alike.
    assert result.ytd_net_settlement is not None
    assert result.ytd_net_settlement.amount == Decimal("150.00")
    assert result.outstanding_balance is not None
    assert result.outstanding_balance.amount == Decimal("150.00")
    assert result.outstanding_balance.from_person_id == ALICE.id
    assert result.outstanding_balance.to_person_id == BOB.id
    assert result.settlement_year.balance is not None
    assert result.settlement_year.balance.amount == Decimal("150.00")
    assert result.settlement_year.balance.from_person_id == ALICE.id
    assert result.settlement_year.charged is not None
    assert result.settlement_year.charged.amount == Decimal("50.00")
    assert result.settlement_year.paid is not None
    assert result.settlement_year.paid.amount == Decimal("200.00")


async def test_net_settlement_partial_payment() -> None:

    txs = [
        make_transaction(
            date=date(2026, 3, 10),
            amount=Decimal("-200.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
    ]
    uow = make_mock_uow(persons=[ALICE, BOB], transactions=txs)

    _set_settlements(
        uow,
        (
            make_settlement(
                amount=Decimal("30.00"),
                from_person_id=BOB.id,
                to_person_id=ALICE.id,
                settled_at=datetime(2026, 4, 1, tzinfo=UTC),
            ),
            2026,
            3,
        ),
    )

    result = await get_dashboard(uow, _make_command())

    # $100 gross - $30 paid = $70 outstanding; the month reads as partial.
    assert result.outstanding_balance is not None
    assert result.outstanding_balance.amount == Decimal("70.00")
    assert result.outstanding_balance.from_person_id == BOB.id
    march = next(e for e in result.month_history if e.month == 3)
    assert march.settlement_status == "partially_settled"


async def test_settlement_year_covers_only_the_requested_year() -> None:
    """The settlement card answers for one calendar year — a prior year's
    open balance rides in the all-time figure but not this one."""

    txs = [
        make_transaction(
            date=date(2025, 11, 4),
            amount=Decimal("-300.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
        make_transaction(
            date=date(2026, 2, 9),
            amount=Decimal("-80.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
        ),
    ]
    uow = make_mock_uow(persons=[ALICE, BOB], transactions=txs)

    result = await get_dashboard(uow, _make_command())

    # All-time: $150 (2025) + $40 (2026). The year row reports 2026 alone.
    assert result.outstanding_balance is not None
    assert result.outstanding_balance.amount == Decimal("190.00")
    assert result.settlement_year.year == 2026
    assert result.settlement_year.balance is not None
    assert result.settlement_year.balance.amount == Decimal("40.00")
    assert result.settlement_year.balance.from_person_id == BOB.id
    assert result.settlement_year.span == ((2026, 2), (2026, 2))


async def test_settlement_year_is_empty_for_a_year_without_activity() -> None:
    uow = make_mock_uow(persons=[ALICE, BOB], transactions=[])

    result = await get_dashboard(uow, _make_command(year=2027))

    assert result.settlement_year.year == 2027
    assert result.settlement_year.balance is None
    assert result.settlement_year.charged is None
    assert result.settlement_year.paid is None
    assert result.settlement_year.span is None


async def test_no_settlements_yields_zero_ytd_total() -> None:

    uow = make_mock_uow(persons=[ALICE, BOB], transactions=[])

    result = await get_dashboard(uow, _make_command())

    assert result.ytd_total_settled == Decimal(0)


async def test_transfer_rows_excluded_from_dashboard_spending_and_ledger() -> None:
    food = make_category_group(name="Food & Dining")
    transfer = make_category_group(name="Transfer", kind="transfer")
    uow = make_mock_uow(
        persons=[ALICE, BOB],
        groups=[food, transfer],
        categories=[
            make_category(name="Dining Out", group_id=food.id),
            make_category(name="Credit Card Payment", group_id=transfer.id),
        ],
        transactions=[
            make_transaction(
                date=date(2026, 3, 5),
                category="Dining Out",
                amount=Decimal("-100.00"),
                payer_person_id=ALICE.id,
                payer_percentage=50,
            ),
            make_transaction(
                date=date(2026, 3, 6),
                category="Credit Card Payment",
                amount=Decimal("-900.00"),
                payer_person_id=ALICE.id,
                payer_percentage=50,
            ),
        ],
    )
    _set_settlements(uow)

    result = await get_dashboard(uow, _make_command(2026, 3))

    assert result.household_spending_month == Decimal("100.00")
    assert result.settlement_year.balance is not None
    assert result.settlement_year.balance.amount == Decimal("50.00")


async def test_personal_scope_figures_come_from_the_shared_lens() -> None:
    """My spending = my share of household + my personal + what my partner
    spotted for me; excluded rows never count."""
    uow = make_mock_uow(persons=[ALICE, BOB])
    txs = [
        make_transaction(
            date=date(2026, 3, 5),
            amount=Decimal("-200.00"),
            payer_person_id=ALICE.id,
            payer_percentage=50,
            household=True,
        ),
        make_transaction(
            date=date(2026, 3, 6),
            amount=Decimal("-40.00"),
            payer_person_id=ALICE.id,
            payer_percentage=100,
            household=False,
            tags=(),
        ),
        make_transaction(
            date=date(2026, 3, 7),
            amount=Decimal("-30.00"),
            payer_person_id=BOB.id,
            payer_percentage=0,
            household=False,
            tags=("alice",),
        ),
        make_transaction(
            date=date(2026, 3, 8),
            amount=Decimal("-999.00"),
            payer_person_id=ALICE.id,
            household=True,
            is_excluded=True,
        ),
    ]
    uow.transactions.get_by_year.return_value = txs
    uow.transactions.get_settlement_relevant_by_date_range.return_value = (
        filter_split_transactions(txs)
    )
    uow.category_group_budgets.get_by_year.return_value = []

    result = await get_dashboard(
        uow,
        GetDashboardCommand(year=2026, month=3, scope="personal", person_id=ALICE.id),
    )

    assert result.personal.household_share_month == Decimal("100.00")
    assert result.personal.personal_spending_month == Decimal("70.00")
    assert result.personal.spending_month == Decimal("170.00")
    assert result.personal.spending_ytd == Decimal("170.00")
    assert result.personal.month_history == [
        PersonalMonthHistoryEntry(
            2026, 3, Decimal("170.00"), Decimal("100.00"), Decimal("70.00")
        )
    ]


async def test_household_card_nets_refunds() -> None:
    uow = make_mock_uow(
        persons=[ALICE, BOB],
        transactions=[
            make_transaction(
                date=date(2026, 3, 5),
                amount=Decimal("-100.00"),
                payer_person_id=ALICE.id,
                payer_percentage=50,
                household=True,
            ),
            make_transaction(
                date=date(2026, 3, 9),
                amount=Decimal("30.00"),
                payer_person_id=ALICE.id,
                payer_percentage=50,
                household=True,
            ),
        ],
    )

    result = await get_dashboard(uow, _make_command(2026, 3))

    march = next(m for m in result.month_history if m.month == 3)
    assert result.household_spending_month == Decimal("70.00")
    assert march.total_household_spending == Decimal("70.00")


async def test_all_scope_nets_refunds_and_never_reads_below_household() -> None:
    """A household refund lowers both cards by the same amount, so the gap
    between "all" and "household" is exactly the personal rows."""
    uow = make_mock_uow(persons=[ALICE, BOB])
    txs = [
        make_transaction(
            date=date(2026, 3, 5),
            amount=Decimal("-500.00"),
            payer_person_id=ALICE.id,
            household=True,
        ),
        make_transaction(
            date=date(2026, 3, 9),
            amount=Decimal("50.00"),
            payer_person_id=ALICE.id,
            household=True,
        ),
        make_transaction(
            date=date(2026, 3, 12),
            amount=Decimal("-100.00"),
            payer_person_id=BOB.id,
            payer_percentage=100,
            household=False,
            tags=(),
        ),
        make_transaction(
            date=date(2026, 3, 13),
            amount=Decimal("-999.00"),
            payer_person_id=ALICE.id,
            household=True,
            is_excluded=True,
        ),
    ]
    uow.transactions.get_by_year.return_value = txs
    uow.transactions.get_settlement_relevant_by_date_range.return_value = (
        filter_split_transactions(txs)
    )

    result = await get_dashboard(
        uow, GetDashboardCommand(year=2026, month=3, scope="all")
    )

    assert result.household_spending_month == Decimal("450.00")
    assert result.total_all_spending_month == Decimal("550.00")
    assert result.total_all_spending_ytd == Decimal("550.00")
    assert result.total_all_spending_month >= result.household_spending_month
    march = next(m for m in result.month_history if m.month == 3)
    assert march.total_all_spending == Decimal("550.00")
    assert march.total_household_spending == Decimal("450.00")


async def test_personal_budget_alerts_list_groups_over_or_near_budget() -> None:
    """Alice's own budgets against her share: over budget first, then near."""
    dining = make_category_group(name="Dining")
    fun = make_category_group(name="Fun")
    books = make_category_group(name="Books")
    groups = [dining, fun, books]
    categories = [make_category(name=g.name, group_id=g.id) for g in groups]
    txs = [
        make_transaction(
            date=date(2026, 3, 5),
            category=category,
            amount=amount,
            payer_person_id=ALICE.id,
            payer_percentage=100,
            household=False,
            tags=(),
        )
        for category, amount in (
            ("Dining", Decimal("-95.00")),
            ("Fun", Decimal("-130.00")),
            ("Books", Decimal("-10.00")),
        )
    ]
    uow = make_mock_uow(
        persons=[ALICE, BOB], groups=groups, categories=categories, transactions=txs
    )
    uow.transactions.get_by_year.return_value = txs
    uow.category_group_budgets.get_by_year.return_value = [
        make_category_group_budget(
            group_id=g.id, monthly_amount=Decimal("100.00"), month=3, person_id=ALICE.id
        )
        for g in groups
    ]

    result = await get_dashboard(
        uow,
        GetDashboardCommand(year=2026, month=3, scope="personal", person_id=ALICE.id),
    )

    uow.category_group_budgets.get_by_year.assert_called_once_with(2026, ALICE.id)
    assert result.personal.budget_alerts == [
        BudgetAlert(fun.id, "Fun", Decimal("100.00"), Decimal("130.00"), "over_budget"),
        BudgetAlert(
            dining.id, "Dining", Decimal("100.00"), Decimal("95.00"), "near_limit"
        ),
    ]
