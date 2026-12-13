from httpx import AsyncClient
import pytest

from tests.integration.conftest import Couple
from tests.integration.work._work import WorkApi


@pytest.fixture
async def work(client: AsyncClient, couple: Couple) -> WorkApi:
    """The Work API as Alice, with Alice and Bob set up."""
    return WorkApi(client, couple)
