"""v1.20.6: delete_item erases an item that never should have been there, with
everything under it and every trace of them."""

from datetime import date
from typing import Any

from src.application.runner import execute_use_case
from src.application.use_cases.home.notices import compose_notices
from tests.integration.api._tokens import create_token
from tests.integration.home._home import read_all, read_history
from tests.integration.home.test_agent_face import mcp_app
from tests.integration.home.test_agent_phases import SAID, World, _world

DRY = {k: v for k, v in SAID.items() if k != "dry_run"}


async def _export(w: World) -> dict[str, Any]:
    """The export, read with a sync token made on the first call."""
    if not hasattr(w, "sync"):
        w.sync = (await create_token(w.client, w.auth, name="sync", role="sync"))[1]
    response = await w.client.get("/api/ext/v1/home/export", auth=w.sync)
    assert response.status_code == 200, response.text
    return response.json()


async def _titles() -> set[str]:
    return {i["title"] for i in (await read_all())["items"]}


async def test_a_dry_run_lists_what_would_go_and_keeps_it() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        out = await w.call("delete_item", item=w.refs["Fence"], **DRY)
        assert out["outcome"] == "would apply"
        assert out["ref"] == w.refs["Fence"]
        assert [u["title"] for u in out["under"]] == ["Set posts", "Hang rails"]
        assert {"Fence", "Set posts", "Hang rails"} <= await _titles()


async def test_a_project_goes_with_its_steps_and_every_trace() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await w.call(
            "update_item", item=w.refs["Set posts"], changes={"notes": "x"}, **SAID
        )
        before = await _export(w)
        out = await w.call("delete_item", item=w.refs["Fence"], **SAID)
        assert out["outcome"] == "applied"
        assert await _titles() == {"Shed", "Level the base", "Gate"}
        assert await w.positions("Shed", "Gate") == [0, 1]
        assert await read_history(client, w.auth, w.ids["Set posts"]) == []
        after = await _export(w)
        gone = {w.ids[t] for t in ("Fence", "Set posts", "Hang rails")}
        left = [c for c in after["changes"] if c["record_id"] in gone]
        assert [(c["field"], c["old_value"]) for c in left] == [
            ("deleted", w.refs["Fence"])
        ]
        assert after["version"] == left[0]["id"] != before["version"]
        await w.review()
        await execute_use_case(compose_notices, date(2026, 12, 21))


async def test_a_blocker_it_set_on_an_item_that_stays_goes_with_its_history() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await w.call(
            "add_blocker", item=w.refs["Level the base"], blocker=w.refs["Set posts"],
            **SAID,
        )  # fmt: skip
        await w.call("delete_item", item=w.refs["Set posts"], **SAID)
        assert (await read_all())["blockers"] == []
        history = await read_history(client, w.auth, w.ids["Level the base"])
        assert w.refs["Set posts"] not in str(history)
        assert await w.positions("Hang rails") == [0]


async def test_a_capture_filed_onto_it_is_open_again() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        _, sync = await create_token(client, w.auth, name="s", role="sync")
        captured = await client.post(
            "/api/ext/v1/notices/captures",
            json={
                "person_id": w.alice, "event_id": "c1", "text": "Paint it",
                "at": "2026-12-20T08:00:00Z",
            },
            auth=sync,
        )  # fmt: skip
        capture = captured.json()["id"]
        filed = await w.call(
            "file_capture",
            capture=capture,
            item=w.refs["Gate"],
            **{k: v for k, v in SAID.items() if k != "source"},
        )
        assert filed["ref"] == w.refs["Gate"]
        await w.call("delete_item", item=w.refs["Gate"], **SAID)
        listed = await w.call("list_captures")
        assert [c["id"] for c in listed["captures"]] == [capture]
        history = await read_history(client, w.auth, capture)
        assert w.refs["Gate"] not in str(history)


async def test_an_item_merged_into_it_refuses_the_delete() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await w.call(
            "apply_batch",
            changes=[
                {"kind": "merge_item", "item": w.refs["Gate"], "into": w.refs["Shed"]}
            ],
            **SAID,
        )
        out = await w.call("delete_item", item=w.refs["Shed"], **SAID)
        assert w.refs["Gate"] in out["error"]
        assert "Shed" in await _titles()
