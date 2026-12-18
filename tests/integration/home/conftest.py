from collections.abc import Callable, Iterator
import json
from typing import Any

from httpx import AsyncClient
import pytest

from src.infrastructure.events.event_bus import event_bus
from tests.integration.conftest import Couple
from tests.integration.home._home import HomeApi


@pytest.fixture
async def home(client: AsyncClient, couple: Couple) -> HomeApi:
    """The Home API as Alice, with Alice and Bob set up."""
    return HomeApi(client, couple)


@pytest.fixture
def heard() -> Iterator[Callable[[], list[dict[str, Any]]]]:
    """Every live event sent since the last call, as the open pages receive them."""
    queue = event_bus.subscribe()

    def drain() -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        while not queue.empty():
            found.append(json.loads(queue.get_nowait()))
        return found

    yield drain
    event_bus.unsubscribe(queue)
