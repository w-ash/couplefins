"""Rule 1 through the API: no loop through blocked-by, parent, and option links together,
and two writes that close a loop together are serialized by the advisory lock."""

import asyncio
import os
from uuid import UUID

from attrs import evolve
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.application.runner import execute_use_case
from src.application.use_cases._shared.home_writes import (
    Actor,
    WriteContext,
    check_no_loop,
)
from src.application.use_cases.home.blockers import add_blocker
from src.domain.entities.home import Blocker
from src.domain.exceptions import LoopError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.infrastructure.persistence.repositories.unit_of_work import UnitOfWork
from tests.integration.home._home import HomeApi, error_code, read_all


async def test_loop_through_a_link_is_refused(home: HomeApi) -> None:
    project = await home.create("project", "Fence")
    posts = await home.create("task", "Set posts", project)
    rails = await home.create("task", "Hang rails", project)
    assert (await home.add_blocker(rails, posts)).status_code == 201

    response = await home.add_blocker(posts, rails)

    assert response.status_code == 422, response.text
    assert error_code(response) == "LOOP"
    assert "W-" in response.json()["error"]["message"]
    assert len((await read_all())["blockers"]) == 1


async def test_loop_through_a_parent_move_is_refused(home: HomeApi) -> None:
    fence = await home.create("project", "Fence")
    shed = await home.create("project", "Shed")
    posts = await home.create("task", "Set posts", fence)
    assert (await home.add_blocker(shed, posts)).status_code == 201

    response = await home.post(
        f"/items/{posts}/move", {"type": "task", "parent_id": shed}
    )

    assert response.status_code == 422, response.text
    assert error_code(response) == "LOOP"
    assert (await home.items())[posts]["parent_id"] == fence


async def test_loop_through_an_options_work_is_refused(home: HomeApi) -> None:
    project = await home.create("project", "Garden")
    decision = await home.create("decision", "Which path", project)
    gravel = await home.create("option", "Gravel", decision)
    spread = await home.create("task", "Spread gravel", gravel)

    response = await home.add_blocker(decision, spread)

    assert response.status_code == 422, response.text
    assert error_code(response) == "LOOP"


async def test_loop_through_an_inherited_blocker_is_refused(home: HomeApi) -> None:
    """A blocker on a parent applies to everything under it, so a child that waits on
    what waits on it closes a loop."""
    kitchen = await home.create("project", "Kitchen")
    tiles = await home.create("task", "Tile the wall", kitchen)
    plumbing = await home.create("project", "Plumbing")
    pipes = await home.create("task", "Move the pipes", plumbing)
    assert (await home.add_blocker(plumbing, tiles)).status_code == 201

    response = await home.add_blocker(kitchen, pipes)

    assert response.status_code == 422, response.text
    assert error_code(response) == "LOOP"


async def test_blocker_on_own_parent_is_refused(home: HomeApi) -> None:
    project = await home.create("project", "Shed")
    roof = await home.create("task", "Felt the roof", project)

    response = await home.add_blocker(project, roof)

    assert response.status_code == 422, response.text
    assert error_code(response) == "LOOP"


async def test_loop_through_a_merged_blocker_is_refused(home: HomeApi) -> None:
    """A blocker that was merged blocks through the item it was merged into."""
    fence = await home.create("project", "Fence")
    posts = await home.create("task", "Set posts", fence)
    survivor = await home.create("task", "Buy rails", fence)
    duplicate = await home.create("task", "Order rails", fence)
    assert (await home.add_blocker(posts, duplicate)).status_code == 201
    merged = await home.post(f"/items/{duplicate}/merge", {"into_id": survivor})
    assert merged.status_code == 200, merged.text

    response = await home.add_blocker(survivor, posts)

    assert response.status_code == 422, response.text
    assert error_code(response) == "LOOP"


async def test_merging_into_a_loop_is_refused_and_a_stored_one_is_found(
    home: HomeApi,
) -> None:
    fence = await home.create("project", "Fence")
    posts = await home.create("task", "Set posts", fence)
    survivor = await home.create("task", "Buy rails", fence)
    duplicate = await home.create("task", "Order rails", fence)
    assert (await home.add_blocker(survivor, posts)).status_code == 201
    assert (await home.add_blocker(posts, duplicate)).status_code == 201
    refused = await home.post(f"/items/{duplicate}/merge", {"into_id": survivor})
    assert refused.status_code == 422, refused.text
    assert error_code(refused) == "LOOP"

    async def merge_past_the_rules(uow: UnitOfWorkProtocol) -> None:
        """Merge as a record from before the rule would hold it."""
        item = await uow.items.get_by_id(UUID(duplicate))
        assert item is not None
        await uow.items.save(
            evolve(item, status="merged", merged_into_id=UUID(survivor))
        )
        await uow.commit()

    await execute_use_case(merge_past_the_rules)
    with pytest.raises(LoopError, match="loop"):
        await execute_use_case(check_no_loop)


async def test_two_concurrent_writes_closing_a_loop_one_is_refused(
    home: HomeApi,
) -> None:
    alice = UUID(home.alice_id)
    url = os.environ["TEST_DATABASE__URL"]
    engine = create_async_engine(url, pool_size=4)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        for round_ in range(3):
            project = await home.create("project", f"Round {round_}")
            first = UUID(await home.create("task", "First", project))
            second = UUID(await home.create("task", "Second", project))

            async def add(item: UUID, blocker: UUID) -> Blocker:
                ctx = WriteContext(actor=Actor.person(alice), why="Race")
                async with sessions() as session, UnitOfWork(session) as uow:
                    return await add_blocker(uow, ctx, item, blocker)

            results = await asyncio.gather(
                add(first, second), add(second, first), return_exceptions=True
            )

            refused = [r for r in results if isinstance(r, LoopError)]
            added = [r for r in results if isinstance(r, Blocker)]
            assert (len(added), len(refused)) == (1, 1), results
    finally:
        await engine.dispose()
    links = (await read_all())["blockers"]
    assert len(links) == 3
