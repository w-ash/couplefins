from collections.abc import Iterable
from uuid import UUID

from pydantic import BaseModel

from src.domain.entities.category import Category
from src.domain.entities.category_group import CategoryGroup, GroupKind
from src.interface.api.schemas.types import Response


class CreateCategoryGroupRequest(BaseModel):
    name: str
    icon: str | None = None
    kind: GroupKind = "expense"


class UpdateCategoryGroupRequest(BaseModel):
    name: str
    kind: GroupKind
    icon: str | None = None


class MappingEntryRequest(BaseModel):
    category: str
    group_id: UUID


class BulkUpdateMappingsRequest(BaseModel):
    mappings: list[MappingEntryRequest]


class UpdateCategoryRequest(BaseModel):
    include_personal: bool


class CategoryResponse(Response):
    name: str
    include_personal: bool


class CategoryGroupResponse(BaseModel):
    id: UUID
    name: str
    icon: str | None
    kind: GroupKind
    categories: list[CategoryResponse]

    @classmethod
    def from_group(
        cls, group: CategoryGroup, categories: Iterable[Category] = ()
    ) -> CategoryGroupResponse:
        return cls(
            id=group.id,
            name=group.name,
            icon=group.icon,
            kind=group.kind,
            categories=sorted(
                map(CategoryResponse.model_validate, categories),
                key=lambda c: c.name,
            ),
        )
