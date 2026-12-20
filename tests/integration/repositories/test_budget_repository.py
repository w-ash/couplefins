from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.persistence.repositories.category_group_budget_repository import (
    CategoryGroupBudgetRepository,
)
from src.infrastructure.persistence.repositories.category_group_repository import (
    CategoryGroupRepository,
)
from tests.fixtures.factories import (
    ALICE,
    make_category_group,
    make_category_group_budget,
)
from tests.integration.seed import seed_person


async def _seed_group(session: AsyncSession) -> str:
    group = make_category_group(name="Food & Dining")
    await CategoryGroupRepository(session).save(group)
    await session.commit()
    return str(group.id)


async def test_reads_only_the_month_or_year_asked_for(db_session: AsyncSession) -> None:
    from uuid import UUID

    group_id = UUID(await _seed_group(db_session))
    repo = CategoryGroupBudgetRepository(db_session)

    for year, month in [(2025, 3), (2026, 1), (2026, 3), (2026, 5)]:
        b = make_category_group_budget(
            group_id=group_id, year=year, month=month, monthly_amount=Decimal("400.00")
        )
        await repo.save(b)
    await db_session.commit()

    results = await repo.get_by_year(2026, None)
    assert sorted((r.year, r.month) for r in results) == [
        (2026, 1),
        (2026, 3),
        (2026, 5),
    ]
    [march] = await repo.get_by_month(2026, 3, None)
    assert (march.group_id, march.year, march.month) == (group_id, 2026, 3)


async def test_upsert_replaces_existing(db_session: AsyncSession) -> None:
    from uuid import UUID

    group_id = UUID(await _seed_group(db_session))
    repo = CategoryGroupBudgetRepository(db_session)

    original = make_category_group_budget(
        group_id=group_id, year=2026, month=1, monthly_amount=Decimal("500.00")
    )
    await repo.save(original)
    await db_session.commit()

    updated = make_category_group_budget(
        id=original.id,
        group_id=group_id,
        year=2026,
        month=1,
        monthly_amount=Decimal("700.00"),
    )
    await repo.save(updated)
    await db_session.commit()

    results = await repo.get_by_month(2026, 1, None)
    assert len(results) == 1
    assert results[0].monthly_amount == Decimal("700.00")


async def test_household_and_personal_coexist(db_session: AsyncSession) -> None:
    from uuid import UUID

    group_id = UUID(await _seed_group(db_session))
    await seed_person(db_session)
    person_id = ALICE.id
    repo = CategoryGroupBudgetRepository(db_session)

    household = make_category_group_budget(
        group_id=group_id,
        year=2026,
        month=1,
        monthly_amount=Decimal("500.00"),
        person_id=None,
    )
    personal = make_category_group_budget(
        group_id=group_id,
        year=2026,
        month=1,
        monthly_amount=Decimal("200.00"),
        person_id=person_id,
    )
    await repo.save(household)
    await repo.save(personal)
    await db_session.commit()

    household_results = await repo.get_by_month(2026, 1, None)
    personal_results = await repo.get_by_month(2026, 1, person_id)

    assert len(household_results) == 1
    assert household_results[0].monthly_amount == Decimal("500.00")
    assert household_results[0].person_id is None

    assert len(personal_results) == 1
    assert personal_results[0].monthly_amount == Decimal("200.00")
    assert personal_results[0].person_id == person_id
