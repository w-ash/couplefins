"""v1.19.0: what the reworking agent needs beyond phases. A move or merge held for the
item's owner when the token acts for someone else, merges in the batch and their undo,
notes held, and Yes to all."""

from typing import Any

from httpx import AsyncClient

from tests.integration.conftest import CookieAuth, login_as_bob
from tests.integration.work.test_agent_face import mcp_app
from tests.integration.work.test_agent_phases import SAID, World, _world


async def _held(client: AsyncClient, auth: CookieAuth) -> list[dict[str, Any]]:
    return (await client.get("/api/v1/work/held", auth=auth)).json()


async def _waiting(client: AsyncClient, auth: CookieAuth) -> list[dict[str, Any]]:
    return (await client.get("/api/v1/work/review/agents", auth=auth)).json()


async def _yes(client: AsyncClient, auth: CookieAuth) -> Any:
    return await client.post(
        "/api/v1/work/review/yes-to-all", json={"token_name": "checker"}, auth=auth
    )


async def _undo_merge(w: World, title: str) -> bool:
    """Undo, as Alice, the agent's merge of the item."""
    writes = (await w.client.get("/api/v1/work/agent-changes", auth=w.auth)).json()
    merge = next(
        x
        for x in writes
        if x["changes"][0]["record_id"] == w.ids[title]
        and any(c["field"] == "merged_into_id" for c in x["changes"])
    )
    response = await w.client.post(
        f"/api/v1/work/changes/{merge['id']}/undo", auth=w.auth
    )
    assert response.status_code == 200, response.text
    return response.json()["undone"]


async def _merge(w: World, *pairs: tuple[str, str]) -> dict[str, Any]:
    return await w.call(
        "apply_work_batch",
        changes=[
            {"kind": "merge_work_item", "item": w.refs[a], "into": w.refs[b]}
            for a, b in pairs
        ],
        **SAID,
    )


class TestOwnerMoves:
    async def test_the_tokens_own_task_moves_under_the_others_project_at_once(
        self,
    ) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.add("Porch", "project", owner=w.bob)
            await w.add("Choose a stain", "decision", "Fence")
            task = await w.call(
                "move_work_item",
                item=w.refs["Set posts"],
                type="task",
                parent=w.refs["Porch"],
                **SAID,
            )
            assert task["outcome"] == "applied"
            decision = await w.call(
                "move_work_item",
                item=w.refs["Choose a stain"],
                type="decision",
                parent=w.refs["Porch"],
                **SAID,
            )
            assert decision["outcome"] == "applied"
            kept = await w.item("Choose a stain")
            assert (kept["parent_id"], kept["owner_person_id"]) == (
                w.ids["Porch"],
                w.alice,
            )
            assert await _held(client, await login_as_bob(client)) == []
            assert await _held(client, w.auth) == []

    async def test_the_others_project_moved_is_held_for_its_owner(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.add("Porch", "project", owner=w.bob)
            out = await w.call(
                "move_work_item",
                item=w.refs["Porch"],
                type="task",
                parent=w.refs["Fence"],
                **SAID,
            )
            assert out["outcome"] == "held"
            assert (await w.item("Porch"))["type"] == "project"
            assert await _held(client, w.auth) == []
            bob = await login_as_bob(client)
            held = await _held(client, bob)
            assert {c["field"] for c in held} == {"type", "parent_id"}
            settled = await client.post(
                f"/api/v1/work/changes/{held[0]['id']}/settle",
                json={"apply": True},
                auth=bob,
            )
            assert settled.status_code == 200, settled.text
            moved = await w.item("Porch")
            assert (moved["type"], moved["parent_id"]) == ("task", w.ids["Fence"])
            assert await _held(client, bob) == []

    async def test_a_batch_holds_only_its_owner_changing_move(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.add("Porch", "project", owner=w.bob)
            out = await w.call(
                "apply_work_batch",
                changes=[
                    {"kind": "update_work_item", "item": w.refs["Fence"],
                     "priority": "must"},
                    {"kind": "move_work_item", "item": w.refs["Porch"],
                     "type": "task", "parent": w.refs["Fence"]},
                ],
                **SAID,
            )  # fmt: skip
            assert [c["outcome"] for c in out["changes"]] == ["applied", "held"]
            assert (await w.read("Fence"))["priority"] == "must"
            assert len(await _held(client, await login_as_bob(client))) == 2


class TestMerges:
    async def test_several_merge_into_one_and_each_undoes(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            out = await _merge(
                w, ("Hang rails", "Set posts"), ("Level the base", "Set posts")
            )
            assert [c["outcome"] for c in out["changes"]] == ["applied", "applied"]
            for title in ("Hang rails", "Level the base"):
                merged = await w.item(title)
                assert (merged["status"], merged["merged_into_id"]) == (
                    "merged",
                    w.ids["Set posts"],
                )
            writes = (
                await client.get("/api/v1/work/agent-changes", auth=w.auth)
            ).json()
            assert w.ids["Set posts"] not in {
                x["changes"][0]["record_id"] for x in writes
            }
            assert await _undo_merge(w, "Hang rails") is True
            back = await w.item("Hang rails")
            assert (back["status"], back["merged_into_id"]) == ("open", None)
            assert (await w.item("Level the base"))["status"] == "merged"
            found = await w.call("get_work_item", item=w.refs["Hang rails"])
            assert found["title"] == "Hang rails"
            assert await _undo_merge(w, "Level the base") is True
            assert (await w.item("Level the base"))["status"] == "open"

    async def test_undo_is_refused_after_the_kept_item_merges_on(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _merge(w, ("Hang rails", "Set posts"))
            later = await client.post(
                f"/api/v1/work/items/{w.ids['Set posts']}/merge",
                json={"into_id": w.ids["Level the base"], "why": "Same job"},
                auth=w.auth,
            )
            assert later.status_code == 200, later.text
            assert await _undo_merge(w, "Hang rails") is False
            assert (await w.item("Hang rails"))["status"] == "merged"

    async def test_a_former_id_that_moved_again_refuses_until_undone_in_turn(
        self,
    ) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _merge(w, ("Hang rails", "Set posts"))
            await _merge(w, ("Set posts", "Level the base"))
            assert await _undo_merge(w, "Hang rails") is False
            assert await _undo_merge(w, "Set posts") is True
            assert await _undo_merge(w, "Hang rails") is True
            assert (await w.item("Hang rails"))["status"] == "open"

    async def test_the_others_item_merged_is_held_for_its_owner(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.add("Porch", "project", owner=w.bob)
            await w.add("Paint the porch", "task", "Porch")
            await w.add("Stain the porch", "task", "Porch")
            out = await _merge(w, ("Paint the porch", "Stain the porch"))
            assert out["changes"][0]["outcome"] == "held"
            assert (await w.item("Paint the porch"))["status"] == "open"
            bob = await login_as_bob(client)
            [held] = await _held(client, bob)
            assert held["field"] == "merged_into_id"
            said = await _yes(client, bob)
            assert said.status_code == 200, said.text
            assert (await w.item("Paint the porch"))["status"] == "merged"


class TestNotes:
    async def test_a_notes_rewrite_waits_for_its_person(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            out = await w.call(
                "update_work_item",
                item=w.refs["Fence"],
                changes={"notes": "Cedar boards"},
                **SAID,
            )
            assert out["fields"][0]["outcome"] == "held"
            assert not (await w.item("Fence"))["notes"]
            made = await w.call(
                "add_work_item",
                type="task",
                title="Dig holes",
                parent=w.refs["Fence"],
                fields={"notes": "Two feet deep"},
                **SAID,
            )
            assert made["status"] == "proposed"


class TestYesToAll:
    async def test_says_yes_to_every_proposal_and_held_change_at_once(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.call("add_work_item", type="project", title="Deck", **SAID)
            await w.call(
                "update_work_item",
                item=w.refs["Fence"],
                changes={"notes": "Cedar boards", "target": "2027-05-01"},
                **SAID,
            )
            assert await _waiting(client, w.auth) == [
                {"token_name": "checker", "proposals": 1, "held": 2, "count": 3}
            ]
            said = await _yes(client, w.auth)
            assert said.json() == {"said_yes": 3}
            fence = await w.item("Fence")
            assert (fence["notes"], fence["target"]) == ("Cedar boards", "2027-05-01")
            found = await w.call("search_work", query="Deck")
            assert found["items"][0]["status"] == "open"
            assert await _waiting(client, w.auth) == []
            assert await _held(client, w.auth) == []

    async def test_one_changed_since_settles_none(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.call("add_work_item", type="project", title="Deck", **SAID)
            await w.call(
                "update_work_item",
                item=w.refs["Shed"],
                changes={"target": "2027-05-01"},
                **SAID,
            )
            await w.call(
                "update_work_item",
                item=w.refs["Fence"],
                changes={"title": "Fence line"},
                **SAID,
            )
            renamed = await client.patch(
                f"/api/v1/work/items/{w.ids['Fence']}",
                json={"changes": {"title": "Back fence"}, "why": "Renamed"},
                auth=w.auth,
            )
            assert renamed.status_code == 200, renamed.text
            said = await _yes(client, w.auth)
            assert said.status_code == 422, said.text
            assert "Back fence: title changed since" in said.text
            assert len(await _held(client, w.auth)) == 2
            assert (await w.item("Shed"))["target"] is None
            found = await w.call("search_work", query="Deck")
            assert found["items"][0]["status"] == "proposed"

    async def test_each_person_settles_only_what_waits_for_them(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.add("Porch", "project", owner=w.bob)
            await w.call(
                "move_work_item",
                item=w.refs["Porch"],
                type="task",
                parent=w.refs["Fence"],
                **SAID,
            )
            await w.call(
                "update_work_item",
                item=w.refs["Fence"],
                changes={"target": "2027-05-01"},
                **SAID,
            )
            assert [a["held"] for a in await _waiting(client, w.auth)] == [1]
            assert (await _yes(client, w.auth)).json() == {"said_yes": 1}
            assert (await w.item("Porch"))["type"] == "project"
            bob = await login_as_bob(client)
            assert [a["held"] for a in await _waiting(client, bob)] == [2]
            assert (await _yes(client, bob)).json() == {"said_yes": 2}
            assert (await w.item("Porch"))["parent_id"] == w.ids["Fence"]

    async def test_nothing_waiting_is_refused(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            said = await _yes(client, w.auth)
            assert said.status_code == 422
            assert "nothing waiting" in said.text


class TestReviewFixes:
    """The second review's findings, each reproduced before its fix."""

    async def test_yes_to_all_checks_a_held_moves_parent(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.add("Porch", "project", owner=w.bob)
            await w.add("Deck", "project", owner=w.bob)
            await w.add("Paint", "task", "Porch")
            await w.call(
                "move_work_item", item=w.refs["Paint"], type="task",
                parent=w.refs["Fence"], **SAID,
            )  # fmt: skip
            bob = await login_as_bob(client)
            moved = await client.post(
                f"/api/v1/work/items/{w.ids['Paint']}/move",
                json={"type": "task", "parent_id": w.ids["Deck"], "why": "Mine"},
                auth=bob,
            )
            assert moved.status_code == 200, moved.text
            said = await _yes(client, bob)
            assert said.status_code == 422, said.text
            assert "Paint: parent_id changed since" in said.text
            assert (await w.item("Paint"))["parent_id"] == w.ids["Deck"]

    async def test_yes_to_all_takes_its_own_earlier_steps(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            deck = await w.call("add_work_item", type="project", title="Deck", **SAID)
            await w.call(
                "update_work_item", item=deck["ref"],
                changes={"title": "Back deck", "owner_person_id": w.alice}, **SAID,
            )  # fmt: skip
            for title in ("Fence A", "Fence B"):
                await w.call(
                    "update_work_item", item=w.refs["Fence"],
                    changes={"title": title}, **SAID,
                )  # fmt: skip
            said = await _yes(client, w.auth)
            assert said.json() == {"said_yes": 5}, said.text
            assert (await w.item("Fence"))["title"] == "Fence B"
            found = await w.call("get_work_item", item=deck["ref"])
            assert (found["title"], found["status"]) == ("Back deck", "open")

    async def test_unmerges_in_one_batch_give_every_former_id_back(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _merge(
                w, ("Hang rails", "Set posts"), ("Set posts", "Level the base")
            )
            assert await _undo_merge(w, "Set posts") is True
            assert await _undo_merge(w, "Hang rails") is True
            kept = await w.call("get_work_item", item=w.refs["Set posts"])
            assert w.refs["Hang rails"] not in kept["former_ids"]
            base = await w.call("get_work_item", item=w.refs["Level the base"])
            assert base["former_ids"] == []

    async def test_a_merged_item_is_not_merged_again(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _merge(w, ("Hang rails", "Set posts"))
            out = await _merge(w, ("Hang rails", "Level the base"))
            assert out.get("code") == "VALIDATION_ERROR", out
            assert "stays merged" in out["error"]

    async def test_a_held_moves_reply_names_its_parent_now(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.add("Porch", "project", owner=w.bob)
            out = await w.call(
                "move_work_item", item=w.refs["Porch"], type="task",
                parent=w.refs["Fence"], **SAID,
            )  # fmt: skip
            assert (out["outcome"], out["type"], out["parent"]) == (
                "held",
                "project",
                None,
            )
