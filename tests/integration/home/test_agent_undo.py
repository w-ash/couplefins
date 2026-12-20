"""v1.19.0: undoing an agent's choice, an agent's No, a failed batch, and a batch's
move and merge, each found by review before its fix."""

from typing import Any

from tests.integration.home._home import agent_changes, read_all
from tests.integration.home.test_agent_face import _capture, call, mcp_app
from tests.integration.home.test_agent_phases import SAID, World, _world
from tests.integration.home.test_agent_rework import _decision, _update


async def _writes(w: World) -> list[dict[str, Any]]:
    return await agent_changes(w.alice)


async def _undo(w: World, change_id: str) -> bool:
    response = await w.client.post(
        f"/api/v1/home/changes/{change_id}/undo", auth=w.auth
    )
    assert response.status_code == 200, response.text
    return response.json()["undone"]


async def _agent_chooses_oak(w: World) -> None:
    out = await w.call(
        "choose_option",
        decision=w.refs["Which wood"],
        options=[w.refs["Oak"]],
        **SAID,
    )
    assert out["status"] == "final", out


async def _alice(w: World, path: str, **body: object) -> None:
    response = await w.client.post(
        f"/api/v1/home/decisions/{w.ids['Which wood']}/{path}",
        json={"why": "her call", **body},
        auth=w.auth,
    )
    assert response.status_code == 200, response.text


async def test_undo_of_a_choice_reopens_a_persons_later_choice() -> None:
    """Agent chooses Oak; Alice reopens and chooses Cedar herself. Undo of the
    agent's choice must write nothing: something changed since."""
    async with mcp_app() as client:
        w = await _world(client)
        await _decision(w)
        await _agent_chooses_oak(w)
        await _alice(w, "reopen")
        await _alice(w, "choose", option_ids=[w.ids["Cedar"]])
        assert (await w.item("Cedar"))["status"] == "decided"
        write = next(
            x
            for x in await _writes(w)
            if x["changes"][0]["record_id"] == w.ids["Which wood"]
        )
        undone = await _undo(w, write["id"])
        after = {t: (await w.item(t))["status"] for t in ("Which wood", "Cedar")}
        assert (undone, after) == (False, {"Which wood": "final", "Cedar": "decided"})


async def test_undo_of_an_agents_choice_on_a_decided_decision_reopens_it() -> None:
    """Alice chooses Oak on a decision of both; the agent's choice then settles it."""
    async with mcp_app() as client:
        w = await _world(client)
        await _decision(w, "both")
        await _alice(w, "choose", option_ids=[w.ids["Oak"]])
        assert (await w.item("Which wood"))["status"] == "decided"
        await _agent_chooses_oak(w)
        choice = next(
            x
            for x in await _writes(w)
            if any(c["new_value"] == "final" for c in x["changes"])
        )
        assert await _undo(w, choice["id"]) is True
        assert (await w.item("Which wood"))["status"] == "open"


async def test_undo_of_a_choice_leaves_its_other_writes_applied() -> None:
    """Undo of the agent's choice reopens the decision; the choice's writes to the
    options and their work must not stay in the review as applied agent changes."""
    async with mcp_app() as client:
        w = await _world(client)
        await _decision(w)
        await _agent_chooses_oak(w)
        assert await w.undo_last("Which wood") is True
        left = {
            title
            for x in await _writes(w)
            for title, i in w.ids.items()
            if x["changes"][0]["record_id"] == i
        }
        assert left == set(), left


async def test_undo_of_an_agents_no_leaves_the_capture_open() -> None:
    """Agent files Alice's capture, makes it Proposed, then says No (reopens the
    capture). Alice undoes the No: the item is Proposed again, so the capture should
    be filed on it again, not open beside it."""
    async with mcp_app() as client:
        w = await _world(client)
        capture = await _capture(client, w.auth, w.alice, "Paint the shed")
        filed = await w.call(
            "file_capture", capture=capture, type="task", title="Paint the shed",
            parent=w.refs["Shed"], why="From the notice", dry_run=False,
        )  # fmt: skip
        ref = filed["ref"]
        assert "error" not in await _update(client, w.writer, ref, status="proposed")
        assert "error" not in await _update(client, w.writer, ref, status="dropped")
        assert len((await call(client, w.writer, "list_captures"))["captures"]) == 1
        whole = await read_all()
        item = next(i for i in whole["items"] if i["title"] == "Paint the shed")
        no = next(
            x
            for x in await _writes(w)
            if x["changes"][0]["record_id"] == item["id"]
            and any(c["new_value"] == "dropped" for c in x["changes"])
        )
        assert await _undo(w, no["id"]) is True
        whole = await read_all()
        status = next(i for i in whole["items"] if i["id"] == item["id"])["status"]
        still_open = (await call(client, w.writer, "list_captures"))["captures"]
        assert (status, len(still_open)) == ("proposed", 0)


async def test_a_failed_batch_keeps_no_merge() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        out = await w.call(
            "apply_batch",
            changes=[
                {"kind": "merge_item", "item": w.refs["Hang rails"],
                 "into": w.refs["Set posts"]},
                {"kind": "merge_item", "item": w.refs["Hang rails"],
                 "into": w.refs["Level the base"]},
            ],
            **SAID,
        )  # fmt: skip
        assert out.get("code") == "VALIDATION_ERROR", out
        assert (await w.item("Hang rails"))["status"] == "open"
        kept = await w.call("get_item", item=w.refs["Set posts"])
        assert kept["former_ids"] == []
        assert await _writes(w) == []


async def test_a_move_and_merge_in_one_batch_undo_together() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        out = await w.call(
            "apply_batch",
            changes=[
                {"kind": "move_item", "item": w.refs["Hang rails"],
                 "type": "task", "parent": w.refs["Shed"]},
                {"kind": "merge_item", "item": w.refs["Hang rails"],
                 "into": w.refs["Level the base"]},
            ],
            **SAID,
        )  # fmt: skip
        assert "error" not in out, out
        assert await w.undo_last("Hang rails") is True
        back = await w.item("Hang rails")
        assert (back["status"], back["parent_id"], back["merged_into_id"]) == (
            "open",
            w.ids["Fence"],
            None,
        )
        assert (await w.call("get_item", item=w.refs["Level the base"]))[
            "former_ids"
        ] == []
        assert await _writes(w) == []


async def test_bob_undoes_the_move_of_his_task_to_alices_project() -> None:
    from tests.integration.conftest import login_as_bob

    async with mcp_app() as client:
        w = await _world(client)
        await w.add("Porch", "project", owner=w.bob)
        await w.add("Sand the porch", "task", "Porch")
        out = await w.call(
            "move_item", item=w.refs["Sand the porch"], type="task",
            parent=w.refs["Fence"], **SAID,
        )  # fmt: skip
        assert "error" not in out, out
        bob = await login_as_bob(client)
        writes = await agent_changes(w.bob)
        write = next(
            x for x in writes if x["changes"][0]["record_id"] == w.ids["Sand the porch"]
        )
        undone = await client.post(f"/api/v1/home/changes/{write['id']}/undo", auth=bob)
        assert undone.json()["undone"] is True, undone.text
        assert (await w.item("Sand the porch"))["parent_id"] == w.ids["Porch"]
