from collections.abc import Callable, Generator

from httpx import AsyncClient
import pytest

from src.config.settings import reset_settings
from tests.integration.conftest import setup_and_login
from tests.integration.work._work import WorkApi


@pytest.fixture
async def work(client: AsyncClient) -> WorkApi:
    """The Work API as Alice, with Alice and Bob set up."""
    persons, auth = await setup_and_login(client)
    return WorkApi(client, auth, persons)


@pytest.fixture
def set_tracker_open(
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[Callable[[bool], None]]:
    """Turn ``TRACKER__OPEN`` on or off for the rest of the test."""

    def _set(open_: bool) -> None:
        monkeypatch.setenv("TRACKER__OPEN", "true" if open_ else "false")
        reset_settings()

    yield _set
    reset_settings()
