from uuid import UUID

import pytest

from src.application.use_cases._shared.entity_lookup import require_all
from src.domain.exceptions import NotFoundError
from tests.fixtures.factories import make_person


async def test_require_all_returns_the_entities_by_id() -> None:
    alice, bob = make_person(), make_person()

    async def fetch(_ids: list[UUID]):
        return [bob, alice]

    found = await require_all(fetch, [alice.id, bob.id], "Person")

    assert found == {bob.id: bob, alice.id: alice}


async def test_require_all_names_the_first_missing_id() -> None:
    alice, bob = make_person(), make_person()

    async def fetch(_ids: list[UUID]):
        return [alice]

    with pytest.raises(NotFoundError, match=f"Person {bob.id} not found"):
        await require_all(fetch, [alice.id, bob.id], "Person")
