from httpx import AsyncClient
import pytest

from tests.integration.conftest import Couple
from tests.integration.home._home import HomeApi


@pytest.fixture
async def home(client: AsyncClient, couple: Couple) -> HomeApi:
    """The Home API as Alice, with Alice and Bob set up."""
    return HomeApi(client, couple)
