"""The SQL one import request sends for a batch the size of the real one.

Against a database across a network each statement is one round trip, so the count,
not the rows, sets the import's time.
"""

from time import perf_counter
from typing import Any

import pytest

from tests.integration.api._tokens import Bearer
from tests.integration.work._big_import import (
    PLANNED,
    REHEARSED,
    Shape,
    big_batch,
    by_kind,
    counted_statements,
)
from tests.integration.work._work import WorkApi, importer_token, send_import


async def _counted_import(
    work: WorkApi, bearer: Bearer, batch: dict[str, Any]
) -> tuple[int, dict[str, int]]:
    with counted_statements() as sent:
        started = perf_counter()
        response = await send_import(work.client, bearer, batch)
        took = perf_counter() - started
    assert response.status_code == 200, response.text
    print(f"\n{len(batch['items'])} items: {len(sent)} statements in {took:.2f}s")
    for kind, count in by_kind(sent):
        print(f"{count:6d}  {kind}")
    return len(sent), response.json()["added"]


@pytest.mark.parametrize("shape", [PLANNED, REHEARSED], ids=["planned", "rehearsed"])
async def test_real_sized_batch_counts_its_statements(
    work: WorkApi, shape: Shape
) -> None:
    bearer = await importer_token(work)

    _, added = await _counted_import(
        work, bearer, big_batch(work.alice_id, work.bob_id, shape=shape)
    )

    assert added == {
        "items": shape.items,
        "links": shape.links,
        "parties": shape.parties,
        "places": shape.places,
        "changes": shape.changes,
    }


async def test_three_times_the_batch_counts_its_statements(work: WorkApi) -> None:
    bearer = await importer_token(work)

    _, added = await _counted_import(
        work, bearer, big_batch(work.alice_id, work.bob_id, scale=3, prefix="B")
    )

    assert added["items"] == 900
