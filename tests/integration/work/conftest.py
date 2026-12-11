from collections.abc import Callable, Generator

from httpx import AsyncClient
import pytest

from src.config.settings import get_settings
from tests.integration.conftest import Couple
from tests.integration.work._work import WorkApi


@pytest.fixture
async def work(client: AsyncClient, couple: Couple) -> WorkApi:
    """The Work API as Alice, with Alice and Bob set up."""
    return WorkApi(client, couple)


@pytest.fixture
def set_tracker_open(
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[Callable[[bool], None]]:
    """Turn ``TRACKER__OPEN`` on or off for the rest of the test."""

    def _set(open_: bool) -> None:
        monkeypatch.setenv("TRACKER__OPEN", "true" if open_ else "false")
        get_settings.cache_clear()

    yield _set
    get_settings.cache_clear()
