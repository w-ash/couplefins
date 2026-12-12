"""The SQL one import request sends for a batch the size of the real one.

Against a database across a network each statement is one round trip, so the count,
not the rows, sets the import's time. The count is fixed whatever the batch's size.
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

# The request's statements: the token check (3), the key, former ID, held place and
# item, and link reads, the persons (for deciders), the refs, the graph lock, and one
# insert per table.
MOST_STATEMENTS = 25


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
async def test_real_sized_batch_sends_a_bounded_number_of_statements(
    work: WorkApi, shape: Shape
) -> None:
    bearer = await importer_token(work)

    count, added = await _counted_import(
        work, bearer, big_batch(work.alice_id, work.bob_id, shape=shape)
    )

    assert added == {
        "items": shape.items,
        "links": shape.links,
        "parties": shape.parties,
        "places": shape.places,
        "changes": shape.changes,
    }
    assert count <= MOST_STATEMENTS


async def test_three_times_the_batch_sends_as_many_statements(work: WorkApi) -> None:
    bearer = await importer_token(work)
    one, _ = await _counted_import(
        work, bearer, big_batch(work.alice_id, work.bob_id, prefix="A")
    )

    three, added = await _counted_import(
        work, bearer, big_batch(work.alice_id, work.bob_id, scale=3, prefix="B")
    )

    assert added["items"] == 900
    assert three == one


async def test_imported_changes_keep_the_order_they_were_recorded_in(
    work: WorkApi,
) -> None:
    """One insert saves the batch's changes; ``seq`` still follows their order."""
    bearer = await importer_token(work)
    batch = big_batch(work.alice_id, work.bob_id)
    response = await send_import(work.client, bearer, batch)
    assert response.status_code == 200, response.text
    task = next(i for i in (await work.items()).values() if i["type"] == "task")

    # Newest first; every change of the import has the same time, so ``seq`` orders.
    fields = [c["field"] for c in reversed(await work.history(task["id"]))]

    assert fields[:3] == ["ref", "type", "title"]
    assert fields.index("parent_id") < fields.index("status") < fields.index("notes")
    assert fields[-1] in {"start", "finish", "place"}
