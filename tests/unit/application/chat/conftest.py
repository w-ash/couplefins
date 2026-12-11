"""Chat handlers run their use cases on one mock unit of work."""

from collections.abc import Callable, Iterator
from unittest.mock import AsyncMock, patch

import pytest

from src.application.chat import tool_executor, tracker_tools
from src.application.chat.pending_actions import pending_action_store
from tests.fixtures.factories import ALICE, BOB
from tests.fixtures.mocks import make_mock_uow, run_on

type Stub = Callable[[str, object], AsyncMock]


@pytest.fixture
def uow() -> Iterator[AsyncMock]:
    """The unit of work every chat handler's use case runs on."""
    uow = make_mock_uow(persons=[ALICE, BOB])
    with (
        patch.object(tool_executor, "execute_use_case", side_effect=run_on(uow)),
        patch.object(tracker_tools, "execute_use_case", side_effect=run_on(uow)),
    ):
        yield uow


@pytest.fixture
def stub(uow: AsyncMock, monkeypatch: pytest.MonkeyPatch) -> Stub:
    """Replace one use case the handlers call with a mock that returns a value."""

    def replace(name: str, returns: object) -> AsyncMock:
        mock = AsyncMock(return_value=returns)
        monkeypatch.setattr(tool_executor, name, mock)
        return mock

    return replace


@pytest.fixture(autouse=True)
def _clear_pending_actions() -> None:
    pending_action_store._actions.clear()
