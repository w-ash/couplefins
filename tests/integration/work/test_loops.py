"""Rule 1 through the API: no loop through blocked-by, parent, and option links together,
and two writes that close a loop together are serialized by the advisory lock."""

import asyncio
import os
from uuid import UUID

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.application.use_cases._shared.tracker_writes import Actor, WriteContext
from src.application.use_cases.work.links import AddLinkCommand, AddLinkUseCase
from src.domain.entities.work import WorkLink
from src.domain.exceptions import LoopError
from src.infrastructure.persistence.repositories.factories import get_unit_of_work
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
                command = AddLinkCommand(
                    item_id=item,
                    blocker_id=blocker,
                    ctx=WriteContext(actor=Actor.person(alice), why="Race"),
                )
                async with sessions() as session:
                    uow = get_unit_of_work(session)
                    return await AddLinkUseCase().execute(command, uow)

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
