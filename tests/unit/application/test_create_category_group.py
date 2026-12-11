from src.application.use_cases.categories import (
    CreateCategoryGroupCommand,
    create_category_group,
)
from tests.fixtures.mocks import make_mock_uow


async def test_creates_group_and_commits() -> None:
    uow = make_mock_uow()
    command = CreateCategoryGroupCommand(name="New Group")

    await create_category_group(uow, command)

    uow.category_groups.save.assert_called_once()
    saved = uow.category_groups.save.call_args[0][0]
    assert saved.name == "New Group"
    uow.commit.assert_called_once()


async def test_creates_transfer_kind_group() -> None:
    uow = make_mock_uow()
    command = CreateCategoryGroupCommand(name="Transfers", kind="transfer")

    await create_category_group(uow, command)

    assert uow.category_groups.save.call_args[0][0].kind == "transfer"
