"""The couple's monthly budgets per spending group: household, or one
person's own."""

from decimal import Decimal
import uuid

import attrs
from attrs import define, field

from src.application.use_cases._shared.command_validators import (
    month_range,
    positive_decimal,
    positive_int,
)
from src.application.use_cases._shared.entity_lookup import require_by_id
from src.application.use_cases._shared.finalization import assert_months_open
from src.domain.entities.category_group import is_spending_kind
from src.domain.entities.category_group_budget import CategoryGroupBudget
from src.domain.exceptions import ForbiddenError, ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


@define(frozen=True, slots=True)
class SaveBudgetCommand:
    group_id: uuid.UUID
    monthly_amount: Decimal = field(validator=positive_decimal)
    year: int = field(validator=positive_int)
    month: int = field(validator=month_range)
    person_id: uuid.UUID | None = None


@define(frozen=True, slots=True)
class UpdateBudgetCommand:
    budget_id: uuid.UUID
    monthly_amount: Decimal = field(validator=positive_decimal)
    person_id: uuid.UUID  # current user — for ownership check


@define(frozen=True, slots=True)
class CopyBudgetsCommand:
    source_year: int = field(validator=positive_int)
    source_month: int = field(validator=month_range)
    target_year: int = field(validator=positive_int)
    target_month: int = field(validator=month_range)
    person_id: uuid.UUID = field()

    def __attrs_post_init__(self) -> None:
        if (self.source_year, self.source_month) == (
            self.target_year,
            self.target_month,
        ):
            raise ValidationError("Source and target month must differ")


@define(frozen=True, slots=True)
class CopyBudgetsResult:
    copied_count: int
    skipped_count: int


async def _require_own_budget(
    uow: UnitOfWorkProtocol, budget_id: uuid.UUID, actor_id: uuid.UUID
) -> CategoryGroupBudget:
    """The budget, in an open month. Raise NotFoundError when it does not
    exist, ForbiddenError when it is another person's, and
    PeriodFinalizedError when its month is finalized."""
    budget = await require_by_id(
        uow.category_group_budgets.get_by_id, budget_id, "Budget"
    )
    if budget.person_id is not None and budget.person_id != actor_id:
        raise ForbiddenError("Cannot modify another person's budget")
    await assert_months_open(uow, [(budget.year, budget.month)])
    return budget


async def list_budgets(
    uow: UnitOfWorkProtocol, person_id: uuid.UUID
) -> list[CategoryGroupBudget]:
    """Every household budget and the person's own budgets."""
    return [
        b
        for b in await uow.category_group_budgets.get_all()
        if b.person_id is None or b.person_id == person_id
    ]


async def save_budget(
    uow: UnitOfWorkProtocol, command: SaveBudgetCommand
) -> CategoryGroupBudget:
    """Set a spending group's budget for one month: add it, or replace the
    amount of the one there."""
    group = await require_by_id(
        uow.category_groups.get_by_id, command.group_id, "Category group"
    )
    if not is_spending_kind(group.kind):
        raise ValidationError("Only spending groups can carry a budget")
    if command.person_id is not None:
        await require_by_id(uow.persons.get_by_id, command.person_id, "Person")
    await assert_months_open(uow, [(command.year, command.month)])

    existing = await uow.category_group_budgets.get_by_month(
        command.year, command.month, command.person_id
    )
    budget_id = (
        next((b.id for b in existing if b.group_id == command.group_id), None)
        or uuid.uuid4()
    )
    saved = await uow.category_group_budgets.save(
        CategoryGroupBudget(
            id=budget_id,
            group_id=command.group_id,
            monthly_amount=command.monthly_amount,
            year=command.year,
            month=command.month,
            person_id=command.person_id,
        )
    )
    await uow.commit()
    return saved


async def update_budget(
    uow: UnitOfWorkProtocol, command: UpdateBudgetCommand
) -> CategoryGroupBudget:
    """Change a budget's monthly amount."""
    existing = await _require_own_budget(uow, command.budget_id, command.person_id)
    saved = await uow.category_group_budgets.save(
        attrs.evolve(existing, monthly_amount=command.monthly_amount)
    )
    await uow.commit()
    return saved


async def delete_budget(
    uow: UnitOfWorkProtocol, budget_id: uuid.UUID, person_id: uuid.UUID
) -> None:
    """Delete a budget, as `person_id` asks."""
    await _require_own_budget(uow, budget_id, person_id)
    await uow.category_group_budgets.delete(budget_id)
    await uow.commit()


async def copy_budgets(
    uow: UnitOfWorkProtocol, command: CopyBudgetsCommand
) -> CopyBudgetsResult:
    """Copy one month's household budgets and the person's own budgets to
    another month. A group that has a budget there already is skipped."""
    await assert_months_open(uow, [(command.target_year, command.target_month)])

    scopes = (None, command.person_id)
    sources = [
        await uow.category_group_budgets.get_by_month(
            command.source_year, command.source_month, person_id
        )
        for person_id in scopes
    ]
    targets = [
        await uow.category_group_budgets.get_by_month(
            command.target_year, command.target_month, person_id
        )
        for person_id in scopes
    ]

    new_budgets: list[CategoryGroupBudget] = []
    skipped = 0
    for person_id, source, target in zip(scopes, sources, targets, strict=True):
        existing = {b.group_id for b in target}
        for b in source:
            if b.group_id in existing:
                skipped += 1
                continue
            new_budgets.append(
                CategoryGroupBudget(
                    id=uuid.uuid4(),
                    group_id=b.group_id,
                    monthly_amount=b.monthly_amount,
                    year=command.target_year,
                    month=command.target_month,
                    person_id=person_id,
                )
            )

    if new_budgets:
        await uow.category_group_budgets.save_batch(new_budgets)
    await uow.commit()
    return CopyBudgetsResult(copied_count=len(new_budgets), skipped_count=skipped)
