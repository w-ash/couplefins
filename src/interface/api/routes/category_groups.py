from uuid import UUID

from fastapi import APIRouter, Depends, Query

from src.application.runner import execute_use_case
from src.application.use_cases import categories
from src.application.use_cases.categories import (
    CreateCategoryGroupCommand,
    MappingEntry,
    UpdateCategoryGroupCommand,
)
from src.infrastructure.events.event_bus import event_bus
from src.interface.api.dependencies import get_current_user
from src.interface.api.schemas.category_groups import (
    BulkUpdateMappingsRequest,
    CategoryGroupResponse,
    CategoryResponse,
    CreateCategoryGroupRequest,
    UpdateCategoryGroupRequest,
    UpdateCategoryRequest,
)

router = APIRouter(tags=["category-groups"], dependencies=[Depends(get_current_user)])


@router.get("/category-groups")
async def get_category_groups() -> list[CategoryGroupResponse]:
    result = await execute_use_case(categories.list_category_groups)
    return [CategoryGroupResponse.from_group(i.group, i.categories) for i in result]


@router.post("/category-groups", status_code=201)
async def post_category_group(
    body: CreateCategoryGroupRequest,
) -> CategoryGroupResponse:
    command = CreateCategoryGroupCommand(name=body.name, icon=body.icon, kind=body.kind)
    group = await execute_use_case(categories.create_category_group, command)
    event_bus.broadcast("category_groups")
    return CategoryGroupResponse.from_group(group)


@router.put("/category-groups/{group_id}")
async def put_category_group(
    group_id: UUID, body: UpdateCategoryGroupRequest
) -> CategoryGroupResponse:
    command = UpdateCategoryGroupCommand(
        id=group_id, name=body.name, icon=body.icon, kind=body.kind
    )
    result = await execute_use_case(categories.update_category_group, command)
    event_bus.broadcast("category_groups")
    return CategoryGroupResponse.from_group(result.group, result.categories)


@router.delete("/category-groups/{group_id}", status_code=204)
async def delete_category_group(
    group_id: UUID,
    move_categories_to: UUID | None = Query(None),
) -> None:
    await execute_use_case(
        categories.delete_category_group, group_id, move_categories_to
    )
    event_bus.broadcast("category_groups")


@router.put("/category-mappings")
async def put_category_mappings(body: BulkUpdateMappingsRequest) -> dict[str, int]:
    updated = await execute_use_case(
        categories.bulk_update_mappings,
        [MappingEntry(category=m.category, group_id=m.group_id) for m in body.mappings],
    )
    event_bus.broadcast("category_groups")
    return {"updated": updated}


@router.get("/category-mappings/unmapped")
async def get_unmapped_categories() -> list[str]:
    return await execute_use_case(categories.list_unmapped_categories)


@router.patch("/categories/{category_name}")
async def patch_category(
    category_name: str, body: UpdateCategoryRequest
) -> CategoryResponse:
    category = await execute_use_case(
        categories.update_category, category_name, body.include_personal
    )
    event_bus.broadcast("category_groups")
    return CategoryResponse.model_validate(category)
