from src.application.use_cases.budgets import list_budgets
from tests.fixtures.factories import ALICE, BOB, make_category_group_budget
from tests.fixtures.mocks import make_mock_uow


async def test_lists_the_household_budgets_and_the_persons_own_only() -> None:
    household = make_category_group_budget(person_id=None)
    alices = make_category_group_budget(person_id=ALICE.id)
    bobs = make_category_group_budget(person_id=BOB.id)
    uow = make_mock_uow()
    uow.category_group_budgets.get_all.return_value = [household, alices, bobs]

    assert await list_budgets(uow, ALICE.id) == [household, alices]
    assert await list_budgets(uow, BOB.id) == [household, bobs]
