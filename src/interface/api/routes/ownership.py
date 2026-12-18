"""``/api/v1/ownership``: the plan model's figures for the Ownership page, on a person's session."""

from uuid import UUID

from fastapi import APIRouter, Depends

from src.application.runner import execute_use_case
from src.application.use_cases.money.snapshots import (
    area_trends,
    area_view,
    cost_lines_for,
)
from src.interface.api.dependencies import get_current_user
from src.interface.api.schemas.money import (
    AreaTrendResponse,
    AreaViewResponse,
    CostLinesResponse,
)

router = APIRouter(tags=["ownership"], dependencies=[Depends(get_current_user)])


@router.get("/ownership/areas")
async def get_areas() -> AreaViewResponse:
    """Each area's figures from the plan model's newest snapshot, as of its date."""
    return AreaViewResponse.from_domain(await execute_use_case(area_view))


@router.get("/ownership/areas/trends")
async def get_area_trends() -> list[AreaTrendResponse]:
    """Each area's budget, committed, and forecast over the snapshot dates, with bands."""
    trends = await execute_use_case(area_trends)
    return [AreaTrendResponse.from_domain(t) for t in trends]


@router.get("/ownership/items/{item_id}/cost-lines")
async def get_cost_lines(item_id: UUID) -> CostLinesResponse:
    """An item's cost lines from the newest snapshot, with their sums."""
    return CostLinesResponse.from_domain(
        await execute_use_case(cost_lines_for, item_id)
    )
