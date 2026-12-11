from uuid import UUID

from fastapi import APIRouter, Depends

from src.application.runner import execute_use_case
from src.application.use_cases import accounts, settlement_merchants
from src.application.use_cases.settlement_merchants import (
    CreateSettlementMerchantCommand,
)
from src.infrastructure.events.event_bus import event_bus
from src.interface.api.dependencies import get_current_user
from src.interface.api.schemas.accounts import (
    AccountResponse,
    AccountsResponse,
    MarkAccountJointRequest,
    MarkAccountJointResponse,
    UnmarkAccountJointResponse,
)
from src.interface.api.schemas.settings import (
    CreateSettlementMerchantRequest,
    SettlementMerchantResponse,
)

router = APIRouter(tags=["settings"], dependencies=[Depends(get_current_user)])


@router.get("/settings/settlement-merchants")
async def get_settlement_merchants() -> list[SettlementMerchantResponse]:
    result = await execute_use_case(settlement_merchants.list_settlement_merchants)
    return [SettlementMerchantResponse.model_validate(m) for m in result]


@router.post("/settings/settlement-merchants", status_code=201)
async def post_settlement_merchant(
    body: CreateSettlementMerchantRequest,
) -> SettlementMerchantResponse:
    command = CreateSettlementMerchantCommand(
        name=body.name,
        merchant_pattern=body.merchant_pattern,
    )
    merchant = await execute_use_case(
        settlement_merchants.create_settlement_merchant, command
    )
    return SettlementMerchantResponse.model_validate(merchant)


@router.delete("/settings/settlement-merchants/{merchant_id}")
async def delete_settlement_merchant(merchant_id: UUID) -> dict[str, bool]:
    await execute_use_case(settlement_merchants.delete_settlement_merchant, merchant_id)
    return {"deleted": True}


@router.get("/settings/accounts")
async def get_accounts() -> AccountsResponse:
    result = await execute_use_case(accounts.list_accounts)
    return AccountsResponse(
        accounts=[AccountResponse.model_validate(a) for a in result]
    )


@router.post("/settings/accounts/joint", status_code=201)
async def mark_account_joint(body: MarkAccountJointRequest) -> MarkAccountJointResponse:
    result = await execute_use_case(accounts.mark_account_joint, body.label)
    event_bus.broadcast("accounts")
    event_bus.broadcast("transactions")
    return MarkAccountJointResponse(
        account=AccountResponse.model_validate(result.account),
        moved_count=result.moved_count,
        dropped_count=result.dropped_count,
    )


# `path` lets a label hold a slash.
@router.delete("/settings/accounts/joint/{label:path}")
async def unmark_account_joint(label: str) -> UnmarkAccountJointResponse:
    moved_count = await execute_use_case(accounts.unmark_account_joint, label)
    event_bus.broadcast("accounts")
    event_bus.broadcast("transactions")
    return UnmarkAccountJointResponse(moved_count=moved_count)
