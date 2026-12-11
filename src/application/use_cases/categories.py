"""The couple's category groups and the Monarch categories mapped to them."""

from pathlib import Path
from typing import NotRequired, TypedDict
import uuid

import attrs
from attrs import define, field
from pydantic import TypeAdapter
from structlog.stdlib import get_logger

from src.application.use_cases._shared.entity_lookup import require_all, require_by_id
from src.domain.entities.category import Category
from src.domain.entities.category_group import (
    CategoryGroup,
    GroupKind,
    is_spending_kind,
)
from src.domain.exceptions import ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.validators import not_blank

logger = get_logger()

# The taxonomy a brand-new database starts with: Monarch's default groups,
# shipped with the code so any fresh environment can boot.
DEFAULT_FIXTURE_PATH = (
    Path(__file__).resolve().parent / "seed_data" / "category_groups.json"
)

# An optional local override, gitignored because it mirrors one household's own
# Monarch settings. Present on the couple's laptops, absent everywhere else.
LOCAL_FIXTURE_PATH = (
    Path(__file__).resolve().parent.parent.parent.parent
    / "data"
    / "category_groups.json"
)


class _CategoryGroupFixture(TypedDict):
    name: str
    icon: str
    categories: list[str]
    kind: NotRequired[GroupKind]


_fixture_adapter = TypeAdapter(list[_CategoryGroupFixture])


@define(frozen=True, slots=True)
class CreateCategoryGroupCommand:
    name: str = field(validator=not_blank)
    icon: str | None = None
    kind: GroupKind = "expense"


@define(frozen=True, slots=True)
class UpdateCategoryGroupCommand:
    id: uuid.UUID
    name: str = field(validator=not_blank)
    # Required, not defaulted: a rename that forgot `kind` would silently
    # turn the Transfer group back into spending.
    kind: GroupKind
    icon: str | None = None


@define(frozen=True, slots=True)
class CategoryGroupWithCategories:
    group: CategoryGroup
    categories: list[Category]


@define(frozen=True, slots=True)
class MappingEntry:
    category: str
    group_id: uuid.UUID


def _fixture_path() -> Path:
    if LOCAL_FIXTURE_PATH.is_file():
        return LOCAL_FIXTURE_PATH
    return DEFAULT_FIXTURE_PATH


async def seed_category_groups(uow: UnitOfWorkProtocol) -> None:
    """Give a new database its starting category groups and categories.
    Do nothing when a group exists."""
    existing_count = await uow.category_groups.count()
    if existing_count > 0:
        logger.info("category_groups_skipped", existing_count=existing_count)
        return

    fixture_data = _fixture_adapter.validate_json(_fixture_path().read_bytes())
    groups: list[CategoryGroup] = []
    categories: list[Category] = []
    for group_data in fixture_data:
        group_id = uuid.uuid4()
        groups.append(
            CategoryGroup(
                id=group_id,
                name=group_data["name"],
                icon=group_data["icon"],
                kind=group_data.get("kind", "expense"),
            )
        )
        categories.extend(
            Category(id=uuid.uuid4(), name=category_name, group_id=group_id)
            for category_name in group_data["categories"]
        )

    await uow.category_groups.save_batch(groups)
    await uow.categories.save_batch(categories)
    await uow.commit()
    logger.info(
        "category_groups_seeded", groups=len(groups), categories=len(categories)
    )


async def list_category_groups(
    uow: UnitOfWorkProtocol,
) -> list[CategoryGroupWithCategories]:
    """Every category group, with the categories mapped to it."""
    groups = await uow.category_groups.get_all()
    cats_by_group: dict[uuid.UUID, list[Category]] = {}
    for cat in await uow.categories.get_all():
        if cat.group_id is not None:
            cats_by_group.setdefault(cat.group_id, []).append(cat)
    return [
        CategoryGroupWithCategories(
            group=group, categories=cats_by_group.get(group.id, [])
        )
        for group in groups
    ]


async def create_category_group(
    uow: UnitOfWorkProtocol, command: CreateCategoryGroupCommand
) -> CategoryGroup:
    """Add a category group."""
    group = CategoryGroup(
        id=uuid.uuid4(), name=command.name, icon=command.icon, kind=command.kind
    )
    saved = await uow.category_groups.save(group)
    await uow.commit()
    return saved


async def update_category_group(
    uow: UnitOfWorkProtocol, command: UpdateCategoryGroupCommand
) -> CategoryGroupWithCategories:
    """Rename a category group, or change its icon or kind, and return it with its
    categories. A group with budgets stays a spending group."""
    existing = await require_by_id(
        uow.category_groups.get_by_id, command.id, "Category group"
    )

    # Every budget on the group blocks the flip, including the
    # partner's personal ones — only a spending group carries budgets.
    if (
        not is_spending_kind(command.kind)
        and is_spending_kind(existing.kind)
        and await uow.category_group_budgets.get_by_group_id(command.id)
    ):
        raise ValidationError(
            "Remove this group's budgets (yours and your partner's) "
            f"before marking it as {'an' if command.kind == 'income' else 'a'} "
            f"{command.kind} group"
        )

    updated = attrs.evolve(
        existing, name=command.name, icon=command.icon, kind=command.kind
    )
    saved = await uow.category_groups.save(updated)
    mapped = [c for c in await uow.categories.get_all() if c.group_id == saved.id]
    await uow.commit()
    return CategoryGroupWithCategories(group=saved, categories=mapped)


async def delete_category_group(
    uow: UnitOfWorkProtocol,
    group_id: uuid.UUID,
    move_categories_to: uuid.UUID | None = None,
) -> None:
    """Delete a category group and its budgets. Its categories move to
    `move_categories_to`, or become unmapped when None."""
    await require_by_id(uow.category_groups.get_by_id, group_id, "Category group")

    if move_categories_to is not None:
        if move_categories_to == group_id:
            raise ValidationError(
                "Cannot move categories to the same group being deleted"
            )
        await require_by_id(
            uow.category_groups.get_by_id, move_categories_to, "Target category group"
        )
        await uow.categories.remap_by_group_id(group_id, move_categories_to)
    else:
        await uow.categories.unmap_by_group_id(group_id)

    await uow.category_group_budgets.delete_by_group_id(group_id)
    await uow.category_groups.delete(group_id)
    await uow.commit()


async def bulk_update_mappings(
    uow: UnitOfWorkProtocol, mappings: list[MappingEntry]
) -> int:
    """Map each category to its group, adding the categories not known yet.
    Return the number of mappings."""
    await require_all(
        uow.category_groups.get_by_ids,
        {entry.group_id for entry in mappings},
        "Category group",
    )
    by_name = {c.name: c for c in await uow.categories.get_all()}

    updated: list[Category] = []
    for entry in mappings:
        existing = by_name.get(entry.category)
        if existing is None:
            updated.append(
                Category(id=uuid.uuid4(), name=entry.category, group_id=entry.group_id)
            )
        else:
            updated.append(attrs.evolve(existing, group_id=entry.group_id))

    await uow.categories.save_batch(updated)
    await uow.commit()
    return len(mappings)


async def list_unmapped_categories(uow: UnitOfWorkProtocol) -> list[str]:
    """The names of the categories mapped to no group, sorted."""
    return sorted(c.name for c in await uow.categories.get_unmapped())


async def update_category(
    uow: UnitOfWorkProtocol, name: str, include_personal: bool
) -> Category:
    """Set whether a category counts personal spending toward the budget."""
    existing = await require_by_id(uow.categories.get_by_name, name, "Category")
    saved = await uow.categories.save(
        attrs.evolve(existing, include_personal=include_personal)
    )
    await uow.commit()
    return saved
