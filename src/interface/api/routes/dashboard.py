from fastapi import APIRouter, Depends, Query

from src.application.runner import execute_use_case
from src.application.use_cases import dashboard
from src.application.use_cases._shared.command_validators import (
    Scope,
    person_for_scope,
)
from src.application.use_cases._shared.household_clock import household_date
from src.application.use_cases.dashboard import GetDashboardCommand
from src.interface.api.dependencies import CurrentUser, get_current_user
from src.interface.api.schemas.dashboard import DashboardResponse
from src.interface.api.schemas.types import Month, Year

router = APIRouter(tags=["dashboard"], dependencies=[Depends(get_current_user)])


@router.get("/dashboard")
async def get_dashboard(
    current_user: CurrentUser,
    year: Year | None = None,
    month: Month | None = None,
    scope: Scope = Query("household"),
) -> DashboardResponse:
    now = household_date()
    command = GetDashboardCommand(
        year=year or now.year,
        month=month,
        scope=scope,
        person_id=person_for_scope(scope, current_user),
    )
    result = await execute_use_case(dashboard.get_dashboard, command)
    return DashboardResponse.from_result(result)
