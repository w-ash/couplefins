from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends

from src.application.runner import execute_use_case
from src.application.use_cases import settle_up, settlements
from src.application.use_cases.settle_up import GetSettleUpDataCommand
from src.application.use_cases.settlements import (
    FindSettlementCandidatesCommand,
    RecordSettlementCommand,
    RecordWaivedSettlementCommand,
)
from src.domain.entities.person import Person
from src.domain.exceptions import ValidationError
from src.infrastructure.events.event_bus import event_bus
from src.interface.api.dependencies import get_current_user
from src.interface.api.schemas.settlements import (
    DeleteSettlementResponse,
    MarkTransactionRequest,
    MarkTransactionResponse,
    RecordSettlementRequest,
    RecordSettlementResponse,
    RecordWaivedSettlementRequest,
    SettlementCandidateResponse,
    SettlementResponse,
    SettleUpDataResponse,
)

router = APIRouter(tags=["settlements"], dependencies=[Depends(get_current_user)])


def _assert_participant(current_user: Person, from_id: UUID, to_id: UUID) -> None:
    if current_user.id not in {from_id, to_id}:
        raise ValidationError("You must be a participant in the settlement")


@router.post("/settlements", status_code=201)
async def record_settlement(
    body: RecordSettlementRequest,
    current_user: Person = Depends(get_current_user),
) -> RecordSettlementResponse:
    _assert_participant(current_user, body.from_person_id, body.to_person_id)
    command = RecordSettlementCommand(
        amount=body.amount,
        from_person_id=body.from_person_id,
        to_person_id=body.to_person_id,
        method=body.method,
        notes=body.notes,
        settled_at=body.settled_at,
        linked_transaction_ids=body.linked_transaction_ids,
        covered_months=[(m.year, m.month) for m in body.covered_months],
    )
    result = await execute_use_case(settlements.record_settlement, command)
    event_bus.broadcast("settlements")
    return RecordSettlementResponse(
        settlement=SettlementResponse.from_domain(result.settlement),
        warnings=result.warnings,
    )


@router.post("/settlements/waive", status_code=201)
async def waive_settlement(
    body: RecordWaivedSettlementRequest,
    current_user: Person = Depends(get_current_user),
) -> RecordSettlementResponse:
    _assert_participant(current_user, body.from_person_id, body.to_person_id)
    command = RecordWaivedSettlementCommand(
        waive_year=body.waive_year,
        from_person_id=body.from_person_id,
        to_person_id=body.to_person_id,
        notes=body.notes,
    )
    result = await execute_use_case(settlements.record_waived_settlement, command)
    event_bus.broadcast("settlements")
    return RecordSettlementResponse(
        settlement=SettlementResponse.from_domain(result.settlement),
        warnings=result.warnings,
    )


@router.get("/settle-up")
async def get_settle_up_data(year: int, month: int) -> SettleUpDataResponse:
    command = GetSettleUpDataCommand(year=year, month=month)
    result = await execute_use_case(settle_up.get_settle_up_data, command)
    return SettleUpDataResponse.from_result(result)


@router.delete("/settlements/{settlement_id}", status_code=200)
async def delete_settlement(
    settlement_id: UUID,
    _current_user: Person = Depends(get_current_user),
) -> DeleteSettlementResponse:
    await execute_use_case(settlements.delete_settlement, settlement_id)
    event_bus.broadcast("settlements")
    return DeleteSettlementResponse(deleted=True)


@router.post("/settlements/mark-transaction", status_code=200)
async def mark_transaction_as_settlement(
    body: MarkTransactionRequest,
    _current_user: Person = Depends(get_current_user),
) -> MarkTransactionResponse:
    await execute_use_case(
        settlements.mark_transaction_as_settlement,
        body.transaction_id,
        body.settlement_id,
        body.is_settlement,
    )
    event_bus.broadcast("settlements")
    return MarkTransactionResponse(
        transaction_id=body.transaction_id, is_settlement=body.is_settlement
    )


@router.get("/settlements/candidates")
async def get_settlement_candidates(
    amount: Decimal,
    year: int | None = None,
    month: int | None = None,
    search_year: int | None = None,
    search_month: int | None = None,
) -> list[SettlementCandidateResponse]:
    command = FindSettlementCandidatesCommand(
        amount=amount,
        year=year,
        month=month,
        search_year=search_year,
        search_month=search_month,
    )
    candidates = await execute_use_case(settlements.find_settlement_candidates, command)
    return [SettlementCandidateResponse.from_domain(c) for c in candidates]


@router.delete("/settlements/{settlement_id}/links/{transaction_id}")
async def unlink_settlement_transaction(
    settlement_id: UUID,
    transaction_id: UUID,
    _current_user: Person = Depends(get_current_user),
) -> dict[str, bool]:
    unlinked = await execute_use_case(
        settlements.unlink_settlement_transaction, settlement_id, transaction_id
    )
    event_bus.broadcast("settlements")
    return {"unlinked": unlinked}
