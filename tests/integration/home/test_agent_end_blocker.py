"""v1.20.10: an agent ends a blocker by the two items it links."""

from tests.integration.home._home import read_history
from tests.integration.home.test_agent_face import mcp_app
from tests.integration.home.test_agent_phases import SAID, World, _world

DRY = {**SAID, "dry_run": True}


async def _wait(w: World, title: str, on: str) -> None:
    out = await w.call("add_blocker", item=w.refs[title], blocker=w.refs[on], **SAID)
    assert out["linked"] is True


async def _drop(w: World, title: str) -> None:
    await w.call(
        "update_item", item=w.refs[title], changes={"status": "dropped"}, **SAID
    )


async def test_a_dry_run_keeps_the_blocker_and_the_call_ends_it() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await _wait(w, "Hang rails", "Set posts")
        pair = {"item": w.refs["Hang rails"], "blocker": w.refs["Set posts"]}

        dry = await w.call("end_blocker", **pair, **DRY)
        assert dry == {
            "dry_run": True,
            "ref": pair["item"],
            "blocker": pair["blocker"],
            "would_end": True,
        }
        assert (await w.read("Hang rails"))["state"] == "blocked"

        ended = await w.call("end_blocker", **pair, agent_label="fence-bot", **SAID)
        assert ended["ended"] is True
        assert ended["url"].endswith(f"/home/tasks/{w.ids['Hang rails']}")
        assert ended["undo_url"].endswith("/home/review")
        read = await w.read("Hang rails")
        assert (read["state"], read["blocked_by"]) == ("ready", [])

        [newest, _] = [
            c
            for c in await read_history(client, w.auth, w.ids["Hang rails"])
            if c["field"] == "blocked_by"
        ]
        assert (newest["old_value"], newest["new_value"]) == (pair["blocker"], None)
        assert (newest["actor_kind"], newest["agent_label"]) == ("agent", "fence-bot")
        assert (newest["why"], newest["source"]) == (SAID["why"], SAID["source"])


async def test_undo_on_the_review_page_brings_the_blocker_back() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await _wait(w, "Hang rails", "Set posts")
        await w.call(
            "end_blocker",
            item=w.refs["Hang rails"],
            blocker=w.refs["Set posts"],
            **SAID,
        )
        assert await w.undo_last("Hang rails") is True
        assert (await w.item("Hang rails"))["blocker_ids"] == [w.ids["Set posts"]]


async def test_a_blocker_of_the_project_is_not_the_steps_to_end() -> None:
    """A step waits on what blocks its project, and only the project's link ends that."""
    async with mcp_app() as client:
        w = await _world(client)
        await _wait(w, "Fence", "Shed")
        out = await w.call(
            "end_blocker", item=w.refs["Set posts"], blocker=w.refs["Shed"], **SAID
        )
        assert out["ended"] is False
        assert "undo_url" not in out
        assert (await w.read("Set posts"))["state"] == "blocked"

        out = await w.call(
            "end_blocker", item=w.refs["Fence"], blocker=w.refs["Shed"], **SAID
        )
        assert out["ended"] is True
        assert (await w.read("Set posts"))["state"] == "ready"


async def test_a_dropped_blocker_ends_and_then_merges_into_what_it_blocked() -> None:
    """A dropped blocker blocks nothing, but its link still closes a loop when it
    merges into the item it blocked; ending the link clears the way."""
    async with mcp_app() as client:
        w = await _world(client)
        await _wait(w, "Hang rails", "Set posts")
        await _drop(w, "Set posts")
        assert (await w.read("Hang rails"))["state"] == "ready"
        merge = {
            "changes": [
                {
                    "kind": "merge_item",
                    "item": w.refs["Set posts"],
                    "into": w.refs["Hang rails"],
                }
            ]
        }
        assert (await w.call("apply_batch", **merge, **SAID))["code"] == "LOOP"

        await w.call(
            "end_blocker",
            item=w.refs["Hang rails"],
            blocker=w.refs["Set posts"],
            **SAID,
        )
        assert (await w.call("apply_batch", **merge, **SAID))["count"] == 1


async def test_a_merged_blocker_ends_by_its_own_ref() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await _wait(w, "Hang rails", "Set posts")
        merge = {
            "kind": "merge_item",
            "item": w.refs["Set posts"],
            "into": w.refs["Level the base"],
        }
        await w.call("apply_batch", changes=[merge], **SAID)
        out = await w.call(
            "end_blocker",
            item=w.refs["Hang rails"],
            blocker=w.refs["Set posts"],
            **SAID,
        )
        assert out["ended"] is True
        assert (await w.item("Hang rails"))["blocker_ids"] == []


async def test_an_unknown_blocker_is_not_found() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        out = await w.call(
            "end_blocker", item=w.refs["Hang rails"], blocker="W-999", **SAID
        )
        assert out["code"] == "NOT_FOUND"
