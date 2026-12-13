"""v1.19.1: the undo review's findings for an agent's non-item changes, each reproduced
before its fix."""

from tests.integration.work.test_agent_face import mcp_app
from tests.integration.work.test_agent_phases import SAID, _world
from tests.integration.work.test_agent_undo_records import (
    _dates,
    _person_date,
    _undo,
    _write,
    _writes,
)


async def test_a_place_renamed_since_keeps_the_review_list() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await w.call("set_work_place", name="Yard", **SAID)
        await w.call("add_work_place", item=w.refs["Set posts"], place="Yard", **SAID)
        await w.call("set_work_place", place="Yard", name="Back yard", **SAID)
        response = await client.get("/api/v1/work/agent-changes", auth=w.auth)
        assert response.status_code == 200, response.text
        placed = await _write(w, "place")
        assert placed["moved"], "the place's name moved since"
        assert await _undo(w, placed) is False
        assert len((await w.item("Set posts"))["place_ids"]) == 1


async def test_a_write_that_changed_only_a_dates_source_undoes() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await _person_date(w, w.ids["Set posts"], "start", "2027-01-04")
        await w.call(
            "set_work_date",
            item=w.refs["Set posts"],
            kind="start",
            value="2027-01-04",
            **SAID,
        )
        write = await _write(w, "start_source")
        assert [c["field"] for c in write["changes"]] == ["start_source"]
        assert await _undo(w, write) is True
        back = (await _dates(w, "Set posts"))["start"]
        assert (back["value"], back["source"]) == ("2027-01-04", "plan")


async def test_a_source_changed_since_is_not_undone() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await _person_date(w, w.ids["Set posts"], "start", "2027-01-04")
        await w.call(
            "set_work_date",
            item=w.refs["Set posts"],
            kind="start",
            value="2027-02-01",
            **SAID,
        )
        response = await client.put(
            f"/api/v1/work/items/{w.ids['Set posts']}/dates/start",
            json={"why": "confirmed", "value": "2027-02-01", "source": "builder call"},
            auth=w.auth,
        )
        assert response.status_code == 200, response.text
        write = await _write(w, "start")
        assert [m["field"] for m in write["moved"]] == ["start_source"]
        assert await _undo(w, write) is False
        back = (await _dates(w, "Set posts"))["start"]
        assert (back["value"], back["source"]) == ("2027-02-01", "builder call")


async def test_a_new_date_undone_keeps_none_of_the_agents_source() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await w.call(
            "set_work_date",
            item=w.refs["Set posts"],
            kind="start",
            value="2027-02-01",
            **SAID,
        )
        assert await _undo(w, await _write(w, "start")) is True
        back = (await _dates(w, "Set posts"))["start"]
        assert (back["value"], back["source"]) == (None, "")


async def test_a_blocker_whose_blocker_merged_still_lists_and_undoes() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await w.call(
            "add_work_blocker",
            item=w.refs["Hang rails"],
            blocker=w.refs["Set posts"],
            **SAID,
        )
        await w.call(
            "apply_work_batch",
            changes=[
                {
                    "kind": "merge_work_item",
                    "item": w.refs["Set posts"],
                    "into": w.refs["Level the base"],
                }
            ],
            **SAID,
        )
        link = next(
            x for x in await _writes(w) if x["changes"][0]["field"] == "blocked_by"
        )
        assert (link["moved"], link["undoable"]) == ([], True)
        assert await _undo(w, link) is True


async def test_an_undo_names_the_change_it_reverses() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await w.call(
            "set_work_party", name="Oak Fence Co", kind="firm", trade="Fencing", **SAID
        )
        await w.call("set_work_party", party="Oak Fence Co", trade="Gates", **SAID)
        write = await _write(w, "trade")
        assert await _undo(w, write) is True
        party_id = write["changes"][0]["record_id"]
        history = (
            await client.get(f"/api/v1/work/records/{party_id}/history", auth=w.auth)
        ).json()
        undone = next(
            c for c in history if c["field"] == "trade" and c["new_value"] == "Fencing"
            and c["actor_kind"] == "person"
        )  # fmt: skip
        assert undone["reverses_change_id"] == write["changes"][0]["id"]
