from datetime import datetime
from decimal import Decimal
import uuid

import attrs
from attrs import Factory, define, field

from src.application.use_cases._shared.command_validators import (
    month_keys,
    positive_decimal,
)
from src.application.use_cases._shared.entity_lookup import require_all
from src.application.use_cases._shared.finalization import (
    assert_months_open,
    months_of,
)
from src.application.use_cases._shared.reconciliation_context import (
    load_reconciliation_context,
)
from src.application.use_cases._shared.settlement_math import load_ledger
from src.application.use_cases._shared.settlement_records import (
    allocate_and_save_portions,
    assert_transactions_not_linked,
    build_settlement,
    derive_direction_from_legs,
    validate_settlement_persons,
)
from src.application.use_cases._shared.transaction_pipeline import (
    NOT_A_SETTLEMENT_LEG,
    reject_joint_rows,
)
from src.domain.constants import CoupleDefaults
from src.domain.entities.settlement import Settlement
from src.domain.entities.settlement_transaction_link import SettlementTransactionLink
from src.domain.entities.transaction import Transaction
from src.domain.exceptions import ValidationError
from src.domain.money import to_cents
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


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


@define(slots=True)
class RecordSettlementUseCase:
    async def execute(
        self, command: RecordSettlementCommand, uow: UnitOfWorkProtocol
    ) -> RecordSettlementResult:
        async with uow:
            await validate_settlement_persons(
                command.from_person_id, command.to_person_id, uow
            )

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

                await assert_transactions_not_linked(
                    uow, command.linked_transaction_ids
                )
                reject_joint_rows(linked_txs, NOT_A_SETTLEMENT_LEG)

                payer_ids = {tx.payer_person_id for tx in linked_txs}
                if (
                    len(linked_txs) >= CoupleDefaults.EXPECTED_PERSON_COUNT
                    and len(payer_ids) == 1
                ):
                    raise ValidationError(
                        "All linked transactions are from the same person"
                    )

            # Lock Month freezes transactions, not payments: recording a
            # settlement is always allowed, but linking flips is_settlement
            # on each linked transaction in its own month.
            await assert_months_open(
                uow,
                months_of(linked_txs),
            )

            warnings: list[str] = []
            if linked_txs:
                best_match = min(
                    abs(abs(tx.amount) - command.amount) for tx in linked_txs
                )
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
            await allocate_and_save_portions(
                uow, saved, ledger.months, command.covered_months
            )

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
