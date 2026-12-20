"""v1.20.3: dragging a project or a step on the Home pages, and its Undo."""

import asyncio
from typing import Any
from uuid import UUID, uuid4

from httpx import Response
import pytest

from src.application.runner import execute_use_case
from src.application.use_cases._shared.home_writes import Actor, WriteContext
from src.application.use_cases.home.export import newest_change_id
from src.application.use_cases.home.items import move_item, reorder_item, update_item
from src.application.use_cases.home.reads import read_home
from src.domain.home_order import StepGroup
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from tests.integration.conftest import Couple
from tests.integration.home._home import HomeApi, error_code


def _step(parent: str) -> dict[str, Any]:
    return {"kind": "step", "parent_id": parent}


def _priority(priority: str | None) -> dict[str, Any]:
    return {"kind": "project", "phase_id": None, "priority": priority}


class Fence:
    """Alice's home: the projects Fence and Shed with no priority and Gate a must, and
    Fence's three steps; ``order`` reads what is in a group."""

    def __init__(self, home: HomeApi) -> None:
        self.home = home
        self.ids: dict[str, str] = {}

    async def build(self) -> Fence:
        for title, priority in (("Fence", None), ("Shed", None), ("Gate", "must")):
            self.ids[title] = await self.home.create(
                "project", title, priority=priority
            )
        for title in ("Posts", "Rails", "Paint"):
            self.ids[title] = await self.home.create("task", title, self.ids["Fence"])
        return self

    async def drag(self, title: str, group: dict[str, Any], **beside: str) -> Response:
        return await self.home.client.post(
            f"/api/v1/home/items/{self.ids[title]}/reorder",
            json={"group": group, **{k: self.ids[v] for k, v in beside.items()}},
            auth=self.home.auth,
        )

    async def dragged(self, title: str, group: dict[str, Any], **beside: str) -> str:
        response = await self.drag(title, group, **beside)
        assert response.status_code == 200, response.text
        return response.json()["change_id"]

    async def patch(self, title: str, **changes: object) -> str:
        response = await self.home.client.patch(
            f"/api/v1/home/items/{self.ids[title]}",
            json={"why": "Alice said so", "changes": changes},
            auth=self.home.auth,
        )
        assert response.status_code == 200, response.text
        assert response.json()["id"] == self.ids[title]
        return response.json()["change_id"]

    async def undo(self, change_id: str) -> bool:
        response = await self.home.post(f"/changes/{change_id}/undo", {})
        assert response.status_code == 200, response.text
        return response.json()["undone"]

    async def order(
        self, parent: str | None = None, priority: str | None = None
    ) -> Any:
        """The titles in a group, checked to sit at 0, 1, 2."""
        parent_id = self.ids[parent] if parent else None
        found = sorted(
            (i["position"], i["title"])
            for i in (await self.home.items()).values()
            if (i["parent_id"], i["priority"]) == (parent_id, priority)
        )
        assert [n for n, _ in found] == list(range(len(found)))
        return [title for _, title in found]


@pytest.fixture
async def fence(home: HomeApi) -> Fence:
    return await Fence(home).build()


async def test_drag_within_a_group_renumbers_and_undoes(fence: Fence) -> None:
    group = _step(fence.ids["Fence"])
    change = await fence.dragged("Paint", group, before_id="Posts")
    assert await fence.order("Fence") == ["Paint", "Posts", "Rails"]
    [drag] = [c for c in await fence.home.history(fence.ids["Paint"]) if c["old_value"]]
    assert (drag["id"], drag["field"], drag["why"]) == (
        change,
        "position",
        "Reordered on the Home page",
    )
    assert not [
        c for c in await fence.home.history(fence.ids["Posts"]) if c["old_value"]
    ]
    assert await fence.undo(change) is True
    assert await fence.order("Fence") == ["Posts", "Rails", "Paint"]
    assert await fence.dragged("Posts", group, before_id="Rails") is None


async def test_drag_into_another_priority_and_undo_restores_both_groups(
    fence: Fence,
) -> None:
    change = await fence.dragged("Fence", _priority("must"), after_id="Gate")
    assert await fence.order(priority="must") == ["Gate", "Fence"]
    assert await fence.order() == ["Shed"]
    assert await fence.undo(change) is True
    assert await fence.order(priority="must") == ["Gate"]
    assert await fence.order() == ["Fence", "Shed"]
    # The same number in both groups: the undo still knows the old place.
    change = await fence.dragged("Fence", _priority("must"), before_id="Gate")
    assert await fence.undo(change) is True
    assert await fence.order() == ["Fence", "Shed"]


async def test_step_dropped_on_another_project_moves_and_undoes(fence: Fence) -> None:
    change = await fence.dragged("Posts", _step(fence.ids["Shed"]))
    assert await fence.order("Shed") == ["Posts"]
    assert await fence.order("Fence") == ["Rails", "Paint"]
    assert await fence.undo(change) is True
    assert await fence.order("Shed") == []
    assert await fence.order("Fence") == ["Posts", "Rails", "Paint"]


async def test_stale_neighbor_is_422(fence: Fence) -> None:
    await fence.dragged("Rails", _step(fence.ids["Shed"]))
    group = _step(fence.ids["Fence"])
    stale = await fence.drag("Paint", group, before_id="Rails")
    assert stale.status_code == 422, stale.text
    assert "Rails is not in that group; reload the list" in stale.text
    both = await fence.drag("Paint", group, before_id="Posts", after_id="Posts")
    assert both.status_code == 422, both.text
    assert "not both" in both.text


async def test_unknown_item_is_404(fence: Fence) -> None:
    fence.ids["Gone"] = str(uuid4())
    group = _step(fence.ids["Fence"])
    for response in (
        await fence.drag("Gone", group),
        await fence.drag("Posts", group, before_id="Gone"),
        await fence.drag("Posts", _step(fence.ids["Gone"])),
    ):
        assert response.status_code == 404, response.text
        assert error_code(response) == "NOT_FOUND"


async def test_undo_after_a_newer_drag_still_puts_the_row_back(fence: Fence) -> None:
    group = _step(fence.ids["Fence"])
    change = await fence.dragged("Paint", group, before_id="Posts")
    await fence.dragged("Rails", group, before_id="Paint")
    assert await fence.order("Fence") == ["Rails", "Paint", "Posts"]
    assert await fence.undo(change) is True
    assert await fence.order("Fence") == ["Rails", "Posts", "Paint"]


async def test_undo_refused_when_priority_changed_since(fence: Fence) -> None:
    change = await fence.dragged("Fence", _priority("must"))
    await fence.patch("Fence", priority="could")
    assert await fence.undo(change) is False
    assert await fence.order(priority="could") == ["Fence"]


async def test_another_persons_write_is_not_undone_by_me(
    fence: Fence, couple: Couple
) -> None:
    change = await fence.dragged("Fence", _priority("must"))
    refused = await fence.home.client.post(
        f"/api/v1/home/changes/{change}/undo", auth=couple.bob
    )
    assert refused.status_code == 422, refused.text
    assert "or your own, can be undone" in refused.text
    assert await fence.order(priority="must") == ["Gate", "Fence"]


async def test_my_confirm_is_not_undone_and_the_other_persons_choice_stands(
    fence: Fence, couple: Couple
) -> None:
    home = fence.home
    colour = await home.create(
        "decision", "Colour", fence.ids["Fence"], decided_by="both"
    )
    white = await home.create("option", "White", colour)
    chosen = await home.choose(colour, white)
    assert chosen.status_code == 200, chosen.text
    confirmed = await home.client.post(
        f"/api/v1/home/decisions/{colour}/confirm", json={"why": "Yes"}, auth=couple.bob
    )
    assert confirmed.status_code == 200, confirmed.text
    confirm = next(c for c in await home.history(colour) if c["new_value"] == "final")
    refused = await home.client.post(
        f"/api/v1/home/changes/{confirm['id']}/undo", auth=couple.bob
    )
    assert refused.status_code == 422, refused.text
    items = await home.items()
    assert (items[colour]["status"], items[white]["status"]) == ("final", "decided")


async def test_done_undoes_through_the_undo_route(fence: Fence) -> None:
    await fence.patch("Posts", status="on_hold")
    done = await fence.patch("Posts", status="done")
    assert await fence.undo(done) is True
    item = (await fence.home.items())[fence.ids["Posts"]]
    assert item["status"] == "on_hold"
    again = await fence.home.post(f"/changes/{done}/undo", {})
    assert again.status_code == 422, again.text
    done = await fence.patch("Posts", status="done")
    await fence.patch("Posts", status="open")
    assert await fence.undo(done) is False
    assert await fence.patch("Posts", status="open") is None


async def test_a_merge_and_its_undo_leave_no_gap_and_no_item_unplaced(
    fence: Fence,
) -> None:
    merged = await fence.home.post(
        f"/items/{fence.ids['Posts']}/merge", {"into_id": fence.ids["Rails"]}
    )
    assert merged.status_code == 200, merged.text
    assert await fence.order("Fence") == ["Posts", "Rails", "Paint"], (
        "it keeps its place"
    )
    await fence.dragged("Paint", _step(fence.ids["Fence"]), before_id="Rails")
    assert await fence.order("Fence") == ["Posts", "Paint", "Rails"]
    history = await fence.home.history(fence.ids["Posts"])
    status = next(c for c in history if c["field"] == "status")
    assert status["new_value"] == "merged"
    assert await fence.undo(status["id"]) is True
    assert await fence.order("Fence") == ["Posts", "Paint", "Rails"]
    assert all(i["position"] is not None for i in (await fence.home.items()).values())


async def test_a_renumber_keeps_a_siblings_concurrent_change(fence: Fence) -> None:
    """A sibling is renamed in one transaction while a drag shifts it in another: both
    stay, whichever commits last."""
    ctx = WriteContext(actor=Actor.person(UUID(fence.home.alice_id)), why="plan")
    posts, paint = UUID(fence.ids["Posts"]), UUID(fence.ids["Paint"])
    group = StepGroup(UUID(fence.ids["Fence"]))
    renamed, dragging = asyncio.Event(), asyncio.Event()

    async def rename(uow: UnitOfWorkProtocol) -> None:
        commit = uow.commit

        async def held() -> None:
            renamed.set()
            await dragging.wait()
            await commit()

        uow.commit = held
        await update_item(uow, ctx, posts, {"title": "Set the posts"})

    async def drag(uow: UnitOfWorkProtocol) -> None:
        await renamed.wait()
        set_positions = uow.items.set_positions

        async def waiting(positions: Any) -> None:
            dragging.set()
            await set_positions(positions)

        uow.items.set_positions = waiting
        await reorder_item(uow, ctx, paint, group, before_id=posts)

    async with asyncio.timeout(10):
        await asyncio.gather(execute_use_case(rename), execute_use_case(drag))
    assert await fence.order("Fence") == ["Paint", "Set the posts", "Rails"]


async def test_two_moves_at_once_in_one_group_leave_no_gap(fence: Fence) -> None:
    ctx = WriteContext(actor=Actor.person(UUID(fence.home.alice_id)), why="plan")
    ids = {k: UUID(v) for k, v in fence.ids.items()}
    async with asyncio.timeout(10):
        await asyncio.gather(
            execute_use_case(
                reorder_item, ctx, ids["Paint"], StepGroup(ids["Fence"]), ids["Posts"]
            ),
            execute_use_case(move_item, ctx, ids["Posts"], "task", ids["Shed"]),
            execute_use_case(update_item, ctx, ids["Rails"], {"position": 0}),
            return_exceptions=True,
        )
    assert set(await fence.order("Fence")) == {"Paint", "Rails"}
    assert await fence.order("Shed") == ["Posts"]


async def test_a_siblings_no_news_survives_a_drag(fence: Fence) -> None:
    """A shift is no news of the sibling: its last change stays where it was."""
    posts = UUID(fence.ids["Posts"])
    before = (await execute_use_case(read_home)).home.last_changed[posts]
    await fence.dragged("Paint", _step(fence.ids["Fence"]), before_id="Posts")
    read = await execute_use_case(read_home)
    assert read.items[posts].position == 1
    assert read.home.last_changed[posts] == before


async def test_the_version_moves_on_a_drag(fence: Fence) -> None:
    before = await execute_use_case(newest_change_id)
    change = await fence.dragged("Fence", _priority("must"), before_id="Gate")
    after = await execute_use_case(newest_change_id)
    assert after != before
    history = await fence.home.history(fence.ids["Fence"])
    assert {after, change} <= {c["id"] for c in history}
