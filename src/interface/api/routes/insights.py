from fastapi import APIRouter, Depends, Query

from src.application.runner import execute_use_case
from src.application.use_cases import insights
from src.application.use_cases._shared.command_validators import (
    PersonScope,
    person_for_scope,
)
from src.application.use_cases.insights import GetSpendingTrendsCommand
from src.interface.api.dependencies import CurrentUser, get_current_user
from src.interface.api.schemas.insights import SpendingTrendsResponse
from src.interface.api.schemas.types import Month, Year

router = APIRouter(tags=["insights"], dependencies=[Depends(get_current_user)])


@router.get("/insights/spending-trends")
async def get_spending_trends(
    current_user: CurrentUser,
    year: Year | None = None,
    month: Month | None = None,
    comparison_year: Year | None = None,
    scope: PersonScope = Query("household"),
) -> SpendingTrendsResponse:
    command = GetSpendingTrendsCommand(
        year=year,
        month=month,
        comparison_year=comparison_year,
        scope=scope,
        person_id=person_for_scope(scope, current_user),
    )
    result = await execute_use_case(insights.get_spending_trends, command)
    return SpendingTrendsResponse.from_result(result)
