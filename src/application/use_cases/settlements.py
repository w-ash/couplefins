"""The couple's settlements: payments between the partners, waivers, and the
rows that carry them."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
import uuid
from uuid import UUID

import attrs
from attrs import Factory, define, evolve, field

from src.application.use_cases._shared.command_validators import (
    month_keys,
    optional_month_range,
    optional_positive_int,
    positive_decimal,
)
from src.application.use_cases._shared.entity_lookup import require_all, require_by_id
from src.application.use_cases._shared.finalization import (
    assert_months_open,
    months_of,
)
from src.application.use_cases._shared.reconciliation_context import (
    ReconciliationContext,
    load_reconciliation_context,
)
from src.application.use_cases._shared.settlement_math import load_ledger
from src.application.use_cases._shared.settlement_records import (
    allocate_and_save_portions,
    assert_legs_match_direction,
    assert_transactions_not_linked,
    build_settlement,
    derive_direction_from_legs,
    validate_settlement_persons,
)
from src.application.use_cases._shared.transaction_pipeline import (
    NOT_A_SETTLEMENT_LEG,
    reject_joint_rows,
)
from src.application.use_cases._shared.transaction_reads import fetch_payer_rows
from src.application.use_cases._shared.upload_status import build_upload_statuses
from src.domain import settlement_matching
from src.domain.constants import CoupleDefaults
from src.domain.entities.settlement import Settlement
from src.domain.entities.settlement_transaction_link import SettlementTransactionLink
from src.domain.entities.transaction import Transaction
from src.domain.exceptions import ValidationError
from src.domain.ledger import MonthKey, SettlementLedger
from src.domain.money import to_cents
from src.domain.months import month_bounds, month_of
from src.domain.reconciliation import SettlementResult
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.settlement_matching import SettlementCandidate


@define(frozen=True, slots=True)
class RecordSettlementCommand:
    amount: Decimal = field(converter=to_cents, validator=positive_decimal)
    from_person_id: uuid.UUID
    to_person_id: uuid.UUID
    method: str
    notes: str = ""
    settled_at: datetime | None = None
    # Transfer legs (the Venmo rows themselves) — excluded from math.
    linked_transaction_ids: list[uuid.UUID] = field(factory=list)
    # The months this payment covers; empty means the settled_at month.
    # Per-month portions are allocated at record time and stored.
    covered_months: list[tuple[int, int]] = field(factory=list, validator=month_keys)


_AMOUNT_MISMATCH_THRESHOLD = Decimal("0.20")


@define(frozen=True, slots=True)
class RecordSettlementResult:
    settlement: Settlement
    warnings: list[str] = Factory(list[str])


async def record_settlement(
    uow: UnitOfWorkProtocol, command: RecordSettlementCommand
) -> RecordSettlementResult:
    """Record a payment from one partner to the other, with the months it covers."""
    await validate_settlement_persons(command.from_person_id, command.to_person_id, uow)

    linked_txs: list[Transaction] = []
    if command.linked_transaction_ids:
        linked_txs = list(
            (
                await require_all(
                    uow.transactions.get_by_ids,
                    command.linked_transaction_ids,
                    "Transaction",
                )
            ).values()
        )

        await assert_transactions_not_linked(uow, command.linked_transaction_ids)
        reject_joint_rows(linked_txs, NOT_A_SETTLEMENT_LEG)

        payer_ids = {tx.payer_person_id for tx in linked_txs}
        if (
            len(linked_txs) >= CoupleDefaults.EXPECTED_PERSON_COUNT
            and len(payer_ids) == 1
        ):
            raise ValidationError("All linked transactions are from the same person")

    # Lock Month freezes transactions, not payments: recording a
    # settlement is always allowed, but linking flips is_settlement
    # on each linked transaction in its own month.
    await assert_months_open(
        uow,
        months_of(linked_txs),
    )

    warnings: list[str] = []
    if linked_txs:
        best_match = min(abs(abs(tx.amount) - command.amount) for tx in linked_txs)
        if best_match > command.amount * _AMOUNT_MISMATCH_THRESHOLD:
            warnings.append(
                f"No linked transaction amount is close to "
                f"settlement amount ${command.amount:,.2f}"
            )

    # Pre-payment balances — the portion plan clears these, so the
    # ledger must be computed before the new settlement is saved.
    ctx = await load_reconciliation_context(uow)
    ledger = (await load_ledger(uow, ctx)).ledger

    # Linked legs are the authority on direction — the stated
    # from/to is only trusted for leg-less (manual) recordings.
    from_person_id = command.from_person_id
    to_person_id = command.to_person_id
    if linked_txs:
        from_person_id, to_person_id = derive_direction_from_legs(
            linked_txs, ctx.person_ids
        )

    settlement = build_settlement(
        from_person_id=from_person_id,
        to_person_id=to_person_id,
        amount=command.amount,
        method=command.method,
        is_waived=False,
        notes=command.notes,
        settled_at=command.settled_at,
    )
    saved = await uow.settlements.save(settlement)
    await allocate_and_save_portions(uow, saved, ledger.months, command.covered_months)

    if linked_txs:
        links = [
            SettlementTransactionLink(
                id=uuid.uuid4(),
                settlement_id=saved.id,
                transaction_id=tx_id,
            )
            for tx_id in command.linked_transaction_ids
        ]
        await uow.settlement_transaction_links.save_batch(links)

        for tx in linked_txs:
            if not tx.is_settlement:
                updated = attrs.evolve(tx, is_settlement=True)
                await uow.transactions.update_mutable_fields(updated)

    await uow.commit()
    return RecordSettlementResult(settlement=saved, warnings=warnings)


@define(frozen=True, slots=True)
class RecordWaivedSettlementCommand:
    from_person_id: uuid.UUID
    to_person_id: uuid.UUID
    # Calendar year whose balance is waived. None waives every open month.
    waive_year: int | None = field(default=None, validator=optional_positive_int)
    notes: str = ""


@define(frozen=True, slots=True)
class RecordWaivedSettlementResult:
    settlement: Settlement
    warnings: list[str] = Factory(list[str])


async def _missing_upload_warnings(
    uow: UnitOfWorkProtocol,
    ctx: ReconciliationContext,
    open_months: list[MonthKey],
) -> list[str]:
    """Warn when the newest waived month lacks an upload — the waived
    amount may be premature."""
    if not open_months:
        return []
    start, end = month_bounds(*max(open_months))
    statuses = build_upload_statuses(
        ctx.persons,
        await uow.uploads.get_by_person_ids_with_transactions_in_date_range(
            ctx.person_ids, start, end
        ),
    )
    return [
        f"No upload from {us.person_name} yet — the waived amount may be premature"
        for us in statuses
        if not us.has_uploaded
    ]


def _waive_scope(
    ledger: SettlementLedger, waive_year: int | None
) -> tuple[SettlementResult | None, list[MonthKey]]:
    """(balance to waive, open months the waiver covers) for the scope."""
    open_months = [
        (m.year, m.month)
        for m in ledger.months
        if m.balance is not None and (waive_year is None or m.year == waive_year)
    ]
    if waive_year is None:
        return ledger.outstanding, open_months
    year_row = next((row for row in ledger.years if row.year == waive_year), None)
    return (year_row.balance if year_row else None), open_months


async def record_waived_settlement(
    uow: UnitOfWorkProtocol, command: RecordWaivedSettlementCommand
) -> RecordWaivedSettlementResult:
    """Waive one calendar year's balance, or every open month.

    A waiver is a settlement whose portions cover the waived months —
    portions keep it inside its year regardless of when it is recorded. No
    period guard: Lock Month freezes transactions, and a waiver touches none.
    """
    await validate_settlement_persons(command.from_person_id, command.to_person_id, uow)

    ctx = await load_reconciliation_context(uow)
    ledger = (await load_ledger(uow, ctx)).ledger

    balance, open_months = _waive_scope(ledger, command.waive_year)
    if balance is None:
        scope = str(command.waive_year) if command.waive_year is not None else "Balance"
        raise ValidationError(f"{scope} is already settled — nothing to waive")
    # A waiver recorded against the wrong direction would double the
    # balance instead of zeroing it (stale UI).
    if (command.from_person_id, command.to_person_id) != (
        balance.from_person_id,
        balance.to_person_id,
    ):
        raise ValidationError("Waive direction does not match the outstanding balance")

    warnings = await _missing_upload_warnings(uow, ctx, open_months)

    settlement = build_settlement(
        from_person_id=command.from_person_id,
        to_person_id=command.to_person_id,
        amount=balance.amount,
        method=None,
        is_waived=True,
        notes=command.notes,
    )
    saved = await uow.settlements.save(settlement)
    await allocate_and_save_portions(uow, saved, ledger.months, open_months)
    await uow.commit()
    return RecordWaivedSettlementResult(settlement=saved, warnings=warnings)


async def delete_settlement(uow: UnitOfWorkProtocol, settlement_id: uuid.UUID) -> None:
    """Delete a settlement with its portions and links. Its linked rows stop being
    settlement rows."""
    settlement = await require_by_id(
        uow.settlements.get_by_id, settlement_id, "Settlement"
    )

    links = await uow.settlement_transaction_links.get_by_settlement_ids([
        settlement.id
    ])
    linked_txs = (
        await uow.transactions.get_by_ids([link.transaction_id for link in links])
        if links
        else []
    )

    # Lock Month freezes transactions, not payments: deleting the
    # settlement record is always allowed, but unlinking flips
    # is_settlement in each linked tx's own month (cross-month links
    # exist via the candidate window).
    await assert_months_open(uow, months_of(linked_txs))

    for tx in linked_txs:
        if tx.is_settlement:
            await uow.transactions.update_mutable_fields(
                evolve(tx, is_settlement=False)
            )

    await uow.settlement_transaction_links.delete_by_settlement_id(settlement.id)
    await uow.settlement_portions.delete_by_settlement_id(settlement.id)
    await uow.settlements.delete(settlement.id)

    await uow.commit()


async def mark_transaction_as_settlement(
    uow: UnitOfWorkProtocol,
    transaction_id: uuid.UUID,
    settlement_id: uuid.UUID | None = None,
    is_settlement: bool = True,
) -> None:
    """Mark a row as a settlement payment, linked to `settlement_id` when given, or
    unmark it."""
    tx = await require_by_id(uow.transactions.get_by_id, transaction_id, "Transaction")

    # Lock Month freezes transactions, not payments: only the tx's
    # own month is guarded (flipping is_settlement changes it).
    settlement = None
    if is_settlement and settlement_id:
        settlement = await require_by_id(
            uow.settlements.get_by_id, settlement_id, "Settlement"
        )
    await assert_months_open(uow, months_of([tx]))
    if is_settlement:
        reject_joint_rows([tx], NOT_A_SETTLEMENT_LEG)

    if is_settlement and settlement_id and settlement:
        await assert_transactions_not_linked(uow, [transaction_id])
        # A leg whose sign and payer contradict the settlement's
        # stored direction is the same corruption the record path
        # derives away — reject it here too.
        assert_legs_match_direction(
            [tx], settlement.from_person_id, settlement.to_person_id
        )
        link = SettlementTransactionLink(
            id=uuid.uuid4(),
            settlement_id=settlement_id,
            transaction_id=transaction_id,
        )
        await uow.settlement_transaction_links.save_batch([link])

    if not is_settlement:
        # Unmarking must drop any stale links, or the transaction
        # would appear as both a recorded payment and an
        # outstanding split.
        await uow.settlement_transaction_links.delete_by_transaction_id(transaction_id)

    if tx.is_settlement != is_settlement:
        updated = attrs.evolve(tx, is_settlement=is_settlement)
        await uow.transactions.update_mutable_fields(updated)

    await uow.commit()


async def unlink_settlement_transaction(
    uow: UnitOfWorkProtocol, settlement_id: UUID, transaction_id: UUID
) -> bool:
    """Unlink a row from a settlement. Return False when it was not linked."""
    await require_by_id(uow.settlements.get_by_id, settlement_id, "Settlement")
    tx = await require_by_id(uow.transactions.get_by_id, transaction_id, "Transaction")

    # Lock Month freezes transactions, not payments: only the tx's
    # own month is guarded (unlinking flips its is_settlement).
    await assert_months_open(uow, [month_of(tx.date)])

    deleted = (
        await uow.settlement_transaction_links.delete_by_settlement_and_transaction(
            settlement_id, transaction_id
        )
    )

    if deleted > 0:
        remaining = await uow.settlement_transaction_links.get_by_transaction_id(
            transaction_id
        )
        if not remaining and tx.is_settlement:
            updated = attrs.evolve(tx, is_settlement=False)
            await uow.transactions.update_mutable_fields(updated)

    await uow.commit()
    return deleted > 0


_DATE_PADDING = timedelta(days=7)


@define(frozen=True, slots=True)
class FindSettlementCandidatesCommand:
    amount: Decimal = field(validator=positive_decimal)
    # Accepted for API compatibility; the search window comes from either the
    # explicit search month or the ledger's outstanding span.
    year: int | None = field(default=None, validator=optional_positive_int)
    month: int | None = field(default=None, validator=optional_month_range)
    search_year: int | None = field(default=None, validator=optional_positive_int)
    search_month: int | None = field(default=None, validator=optional_month_range)


async def _resolve_window(
    uow: UnitOfWorkProtocol, command: FindSettlementCandidatesCommand, today: date
) -> tuple[date, date] | None:
    """Explicit search month → that month; otherwise the outstanding span's
    start through today; nothing outstanding → None.

    The settling transfer is almost always dated in the current month —
    after the outstanding span it clears — so the default window must reach
    today, not stop at the span's newest open month, or the primary
    settle-up candidate never surfaces.
    """
    if command.search_year is not None and command.search_month is not None:
        return month_bounds(command.search_year, command.search_month)

    ctx = await load_reconciliation_context(uow)
    ledger = (await load_ledger(uow, ctx)).ledger
    span = ledger.span
    if span is None:
        return None
    start = date(span[0][0], span[0][1], 1)
    _, span_end = month_bounds(*span[1])
    return start, max(span_end, today)


async def find_settlement_candidates(
    uow: UnitOfWorkProtocol,
    command: FindSettlementCandidatesCommand,
    *,
    today: date | None = None,
) -> list[SettlementCandidate]:
    """The rows that may be the payment settling `command.amount`. The default window
    runs to `today` (today in UTC when None)."""
    window = await _resolve_window(uow, command, today or datetime.now(UTC).date())
    if window is None:
        return []
    start, end = window

    transactions = await fetch_payer_rows(uow, (start, end + _DATE_PADDING))
    merchants = await uow.settlement_merchants.get_all()

    return settlement_matching.find_settlement_candidates(
        transactions, command.amount, merchants
    )
