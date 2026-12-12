"""Rule 1 through the API: no loop through blocked-by, parent, and option links together,
and two writes that close a loop together are serialized by the advisory lock."""

import asyncio
import os
from uuid import UUID

from attrs import evolve
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.application.runner import execute_use_case
from src.application.use_cases._shared.tracker_writes import Actor, WriteContext
from src.application.use_cases.work.checks import run_checks
from src.application.use_cases.work.links import add_link
from src.domain.entities.work import WorkLink
from src.domain.exceptions import LoopError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.infrastructure.persistence.repositories.unit_of_work import UnitOfWork
from tests.integration.work._work import WorkApi, error_code


async def test_loop_through_a_link_is_refused(work: WorkApi) -> None:
    project = await work.create("project", "Fence")
    posts = await work.create("task", "Set posts", project)
    rails = await work.create("task", "Hang rails", project)
    assert (await work.link(rails, posts)).status_code == 201

    response = await work.link(posts, rails)

    assert response.status_code == 422, response.text
    assert error_code(response) == "LOOP"
    assert "W-" in response.json()["error"]["message"]
    assert len((await work.tracker())["links"]) == 1


async def test_loop_through_a_parent_move_is_refused(work: WorkApi) -> None:
    fence = await work.create("project", "Fence")
    shed = await work.create("project", "Shed")
    posts = await work.create("task", "Set posts", fence)
    assert (await work.link(shed, posts)).status_code == 201

    response = await work.post(
        f"/items/{posts}/move", {"type": "task", "parent_id": shed}
    )

    assert response.status_code == 422, response.text
    assert error_code(response) == "LOOP"
    assert (await work.items())[posts]["parent_id"] == fence


async def test_loop_through_an_options_work_is_refused(work: WorkApi) -> None:
    project = await work.create("project", "Garden")
    decision = await work.create("decision", "Which path", project)
    gravel = await work.create("option", "Gravel", decision)
    spread = await work.create("task", "Spread gravel", gravel)

    response = await work.link(decision, spread)

    assert response.status_code == 422, response.text
    assert error_code(response) == "LOOP"


async def test_loop_through_an_inherited_blocker_is_refused(work: WorkApi) -> None:
    """A blocker on a parent applies to everything under it, so a child that waits on
    what waits on it closes a loop."""
    kitchen = await work.create("project", "Kitchen")
    tiles = await work.create("task", "Tile the wall", kitchen)
    plumbing = await work.create("project", "Plumbing")
    pipes = await work.create("task", "Move the pipes", plumbing)
    assert (await work.link(plumbing, tiles)).status_code == 201

    response = await work.link(kitchen, pipes)

    assert response.status_code == 422, response.text
    assert error_code(response) == "LOOP"


async def test_blocker_on_own_parent_is_refused(work: WorkApi) -> None:
    project = await work.create("project", "Shed")
    roof = await work.create("task", "Felt the roof", project)

    response = await work.link(project, roof)

    assert response.status_code == 422, response.text
    assert error_code(response) == "LOOP"


async def test_loop_through_a_merged_blocker_is_refused(work: WorkApi) -> None:
    """A blocker that was merged blocks through the item it was merged into."""
    fence = await work.create("project", "Fence")
    posts = await work.create("task", "Set posts", fence)
    survivor = await work.create("task", "Buy rails", fence)
    duplicate = await work.create("task", "Order rails", fence)
    assert (await work.link(posts, duplicate)).status_code == 201
    merged = await work.post(f"/items/{duplicate}/merge", {"into_id": survivor})
    assert merged.status_code == 200, merged.text

    response = await work.link(survivor, posts)

    assert response.status_code == 422, response.text
    assert error_code(response) == "LOOP"


async def test_merging_into_a_loop_is_refused_and_checks_find_one(
    work: WorkApi,
) -> None:
    fence = await work.create("project", "Fence")
    posts = await work.create("task", "Set posts", fence)
    survivor = await work.create("task", "Buy rails", fence)
    duplicate = await work.create("task", "Order rails", fence)
    assert (await work.link(survivor, posts)).status_code == 201
    assert (await work.link(posts, duplicate)).status_code == 201
    refused = await work.post(f"/items/{duplicate}/merge", {"into_id": survivor})
    assert refused.status_code == 422, refused.text
    assert error_code(refused) == "LOOP"

    async def merge_past_the_rules(uow: UnitOfWorkProtocol) -> None:
        """Merge as a record from before the rule would hold it."""
        item = await uow.work_items.get_by_id(UUID(duplicate))
        assert item is not None
        await uow.work_items.save(
            evolve(item, status="merged", merged_into_id=UUID(survivor))
        )
        await uow.commit()

    await execute_use_case(merge_past_the_rules)
    checks = await execute_use_case(run_checks)
    assert checks.loops
    assert not checks.passed


async def test_two_concurrent_writes_closing_a_loop_one_is_refused(
    work: WorkApi,
) -> None:
    alice = UUID(work.alice_id)
    url = os.environ["TEST_DATABASE__URL"]
    engine = create_async_engine(url, pool_size=4)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        for round_ in range(3):
            project = await work.create("project", f"Round {round_}")
            first = UUID(await work.create("task", "First", project))
            second = UUID(await work.create("task", "Second", project))

            async def add(item: UUID, blocker: UUID) -> WorkLink:
                ctx = WriteContext(actor=Actor.person(alice), why="Race")
                async with sessions() as session, UnitOfWork(session) as uow:
                    return await add_link(uow, ctx, item, blocker)

            results = await asyncio.gather(
                add(first, second), add(second, first), return_exceptions=True
            )

            refused = [r for r in results if isinstance(r, LoopError)]
            added = [r for r in results if isinstance(r, WorkLink)]
            assert (len(added), len(refused)) == (1, 1), results
    finally:
        await engine.dispose()
    links = (await work.tracker())["links"]
    assert len(links) == 3
