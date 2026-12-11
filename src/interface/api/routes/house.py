from uuid import UUID

from fastapi import APIRouter, Depends

from src.application.runner import execute_use_case
from src.application.use_cases import loans, obligations
from src.application.use_cases.delete_manual_transaction import (
    DeleteManualTransactionCommand,
    DeleteManualTransactionUseCase,
)
from src.application.use_cases.get_co_owned_asset import (
    GetCoOwnedAssetCommand,
    GetCoOwnedAssetUseCase,
)
from src.application.use_cases.get_house import GetHouseCommand, GetHouseUseCase
from src.application.use_cases.list_manual_transactions import (
    ListManualTransactionsCommand,
    ListManualTransactionsUseCase,
)
from src.application.use_cases.record_manual_transaction import (
    RecordManualTransactionUseCase,
)
from src.application.use_cases.save_co_owned_asset import SaveCoOwnedAssetUseCase
from src.domain.entities.person import Person
from src.infrastructure.events.event_bus import event_bus
from src.interface.api.dependencies import get_current_user
from src.interface.api.schemas.house import (
    CloseLoanRequest,
    CoOwnedAssetResponse,
    CreateLoanRequest,
    CreateObligationRequest,
    HouseResponse,
    LoanPaymentObligationsRequest,
    LoanRecordResponse,
    LoanStatementRequest,
    ManualEntryResponse,
    ObligationCandidateResponse,
    ObligationPaymentRequest,
    ObligationRecordResponse,
    RecordManualTransactionRequest,
    ReplaceLoanRequest,
    ReplaceLoanResponse,
    SaveCoOwnedAssetRequest,
    UpdateObligationRequest,
)

router = APIRouter(tags=["house"], dependencies=[Depends(get_current_user)])


@router.get("/house")
async def get_house() -> HouseResponse:
    command = GetHouseCommand()
    result = await execute_use_case(lambda uow: GetHouseUseCase().execute(command, uow))
    return HouseResponse.from_result(result)


@router.get("/house/asset")
async def get_co_owned_asset() -> CoOwnedAssetResponse | None:
    command = GetCoOwnedAssetCommand()
    result = await execute_use_case(
        lambda uow: GetCoOwnedAssetUseCase().execute(command, uow)
    )
    return CoOwnedAssetResponse.from_domain(result.asset) if result.asset else None


@router.put("/house/asset")
async def save_co_owned_asset(body: SaveCoOwnedAssetRequest) -> CoOwnedAssetResponse:
    command = body.to_command()
    result = await execute_use_case(
        lambda uow: SaveCoOwnedAssetUseCase().execute(command, uow)
    )
    event_bus.broadcast("house")
    return CoOwnedAssetResponse.from_domain(result.asset)


@router.get("/house/manual-entries")
async def list_manual_entries() -> list[ManualEntryResponse]:
    command = ListManualTransactionsCommand()
    result = await execute_use_case(
        lambda uow: ListManualTransactionsUseCase().execute(command, uow)
    )
    return [ManualEntryResponse.from_domain(tx) for tx in result.transactions]


@router.post("/house/manual-entries", status_code=201)
async def record_manual_entry(
    body: RecordManualTransactionRequest,
    current_user: Person = Depends(get_current_user),
) -> ManualEntryResponse:
    command = body.to_command(entered_by=current_user.id)
    result = await execute_use_case(
        lambda uow: RecordManualTransactionUseCase().execute(command, uow)
    )
    event_bus.broadcast("house", "transactions", "accounts")  # first adds the account
    return ManualEntryResponse.from_domain(result.transaction)


@router.delete("/house/manual-entries/{transaction_id}")
async def delete_manual_entry(transaction_id: UUID) -> dict[str, bool]:
    command = DeleteManualTransactionCommand(transaction_id=transaction_id)
    result = await execute_use_case(
        lambda uow: DeleteManualTransactionUseCase().execute(command, uow)
    )
    event_bus.broadcast("house", "transactions")
    return {"deleted": result.deleted}


@router.get("/house/loans")
async def list_loans() -> list[LoanRecordResponse]:
    result = await execute_use_case(loans.list_loans)
    return [LoanRecordResponse.model_validate(loan) for loan in result]


@router.post("/house/loans", status_code=201)
async def create_loan(body: CreateLoanRequest) -> LoanRecordResponse:
    loan = await execute_use_case(loans.create_loan, body.to_terms())
    event_bus.broadcast("house")
    return LoanRecordResponse.model_validate(loan)


@router.post("/house/loans/{loan_id}/replace", status_code=201)
async def replace_loan(loan_id: UUID, body: ReplaceLoanRequest) -> ReplaceLoanResponse:
    result = await execute_use_case(
        loans.replace_loan, loan_id, body.closed_on, body.to_terms()
    )
    event_bus.broadcast("house")
    return ReplaceLoanResponse.model_validate(result)


@router.post("/house/loans/{loan_id}/close")
async def close_loan(loan_id: UUID, body: CloseLoanRequest) -> LoanRecordResponse:
    loan = await execute_use_case(loans.close_loan, loan_id, body.closed_on)
    event_bus.broadcast("house")
    return LoanRecordResponse.model_validate(loan)


@router.put("/house/loans/{loan_id}/statement")
async def update_loan_statement(
    loan_id: UUID, body: LoanStatementRequest
) -> LoanRecordResponse:
    loan = await execute_use_case(loans.update_loan_statement, body.to_command(loan_id))
    event_bus.broadcast("house")
    return LoanRecordResponse.model_validate(loan)


@router.delete("/house/loans/{loan_id}")
async def delete_loan(loan_id: UUID) -> dict[str, bool]:
    await execute_use_case(loans.delete_loan, loan_id)
    event_bus.broadcast("house")
    return {"deleted": True}


@router.post("/house/loans/{loan_id}/payment-obligations", status_code=201)
async def add_loan_payment_obligations(
    loan_id: UUID, body: LoanPaymentObligationsRequest
) -> list[ObligationRecordResponse]:
    added = await execute_use_case(
        loans.add_loan_payment_obligations, body.to_command(loan_id)
    )
    event_bus.broadcast("house")
    return [ObligationRecordResponse.model_validate(o) for o in added]


@router.get("/house/obligations")
async def list_obligations() -> list[ObligationRecordResponse]:
    result = await execute_use_case(obligations.list_obligations)
    return [ObligationRecordResponse.model_validate(o) for o in result]


@router.post("/house/obligations", status_code=201)
async def create_obligation(body: CreateObligationRequest) -> ObligationRecordResponse:
    obligation = await execute_use_case(obligations.create_obligation, body.to_terms())
    event_bus.broadcast("house")
    return ObligationRecordResponse.model_validate(obligation)


@router.put("/house/obligations/{obligation_id}")
async def update_obligation(
    obligation_id: UUID, body: UpdateObligationRequest
) -> ObligationRecordResponse:
    obligation = await execute_use_case(
        obligations.update_obligation, obligation_id, body.to_terms()
    )
    event_bus.broadcast("house")
    return ObligationRecordResponse.model_validate(obligation)


@router.delete("/house/obligations/{obligation_id}")
async def delete_obligation(obligation_id: UUID) -> dict[str, bool]:
    await execute_use_case(obligations.delete_obligation, obligation_id)
    event_bus.broadcast("house")
    return {"deleted": True}


@router.put("/house/obligations/{obligation_id}/payment")
async def mark_obligation_paid(
    obligation_id: UUID, body: ObligationPaymentRequest
) -> ObligationRecordResponse:
    obligation = await execute_use_case(
        obligations.mark_obligation_paid, obligation_id, body.transaction_id
    )
    event_bus.broadcast("house")
    return ObligationRecordResponse.model_validate(obligation)


@router.get("/house/obligations/{obligation_id}/candidates")
async def find_obligation_payment_candidates(
    obligation_id: UUID,
) -> list[ObligationCandidateResponse]:
    candidates = await execute_use_case(
        obligations.find_obligation_payment_candidates, obligation_id
    )
    return [ObligationCandidateResponse.from_domain(c) for c in candidates]
