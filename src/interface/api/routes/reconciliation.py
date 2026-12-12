from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from src.application.runner import execute_use_case
from src.application.use_cases import periods, reconciliation
from src.application.use_cases._shared.command_validators import person_for_scope
from src.application.use_cases._shared.household_clock import household_date
from src.application.use_cases._shared.transaction_reads import TagFilter
from src.application.use_cases.periods import (
    FinalizePeriodCommand,
    UnfinalizePeriodCommand,
)
from src.application.use_cases.reconciliation import GetReconciliationCommand
from src.domain.months import month_bounds
from src.infrastructure.events.event_bus import event_bus
from src.interface.api.dependencies import CurrentUser, get_current_user
from src.interface.api.schemas.reconciliation import (
    FinalizePeriodRequest,
    PeriodStatusResponse,
    ReconciliationQuery,
    ReconciliationResponse,
    UnfinalizePeriodRequest,
)

router = APIRouter(tags=["reconciliation"], dependencies=[Depends(get_current_user)])


@router.get("/reconciliation")
async def get_reconciliation(
    query: Annotated[ReconciliationQuery, Query()],
    current_user: CurrentUser,
) -> ReconciliationResponse:
    command = _build_command(query, person_for_scope(query.scope, current_user))
    result = await execute_use_case(reconciliation.get_reconciliation, command)
    return ReconciliationResponse.from_result(result)


def _build_command(
    query: ReconciliationQuery, person_id: UUID | None
) -> GetReconciliationCommand:
    tag_filter = TagFilter(
        tags=tuple(query.tags) if query.tags else None, prefix=query.tag_prefix
    )
    start_date, end_date = query.start_date, query.end_date
    if start_date is not None and end_date is not None:
        window = (start_date, end_date)
    else:
        now = household_date()
        window = month_bounds(query.year or now.year, query.month or now.month)
    return GetReconciliationCommand(
        *window, scope=query.scope, person_id=person_id, tag_filter=tag_filter
    )


@router.post("/reconciliation/finalize")
async def finalize_period(body: FinalizePeriodRequest) -> PeriodStatusResponse:
    command = FinalizePeriodCommand(year=body.year, month=body.month, notes=body.notes)
    period = await execute_use_case(periods.finalize_period, command)
    event_bus.broadcast("reconciliation")
    return PeriodStatusResponse.from_domain(period)


@router.post("/reconciliation/unfinalize")
async def unfinalize_period(body: UnfinalizePeriodRequest) -> PeriodStatusResponse:
    command = UnfinalizePeriodCommand(year=body.year, month=body.month)
    period = await execute_use_case(periods.unfinalize_period, command)
    event_bus.broadcast("reconciliation")
    return PeriodStatusResponse.from_domain(period)
