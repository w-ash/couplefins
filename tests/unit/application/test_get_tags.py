from src.application.use_cases.transactions import get_tags
from tests.fixtures.mocks import make_mock_uow


class TestGetTags:
    async def test_returns_distinct_tags(self) -> None:
        uow = make_mock_uow()
        uow.transactions.get_distinct_tags.return_value = ["s50", "shared"]

        result = await get_tags(uow)

        assert result == ["s50", "shared"]
        uow.transactions.get_distinct_tags.assert_called_once()

    async def test_returns_empty_list_when_no_tags(self) -> None:
        uow = make_mock_uow()
        uow.transactions.get_distinct_tags.return_value = []

        result = await get_tags(uow)

        assert result == []
