"""v1.19.1: every item a tool names carries its page, and every write its Undo's page."""

from tests.integration.home.test_agent_face import mcp_app
from tests.integration.home.test_agent_phases import SAID, _world


class TestLinks:
    async def test_reads_give_each_items_page(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            found = await w.call("search_items", query="Set posts")
            [item] = found["items"]
            assert item["url"] == f"/home/tasks/{w.ids['Set posts']}"
            full = await w.call("get_item", item=w.refs["Fence"])
            assert full["url"] == f"/home/projects/{w.ids['Fence']}"

    async def test_a_write_gives_the_page_and_where_to_undo_it(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            dry = await w.call(
                "update_item",
                item=w.refs["Set posts"],
                changes={"lead_time_days": 3},
                **{**SAID, "dry_run": True},
            )
            assert "url" not in dry
            assert "undo_url" not in dry
            out = await w.call(
                "update_item",
                item=w.refs["Set posts"],
                changes={"lead_time_days": 3},
                **SAID,
            )
            assert out["url"] == f"/home/tasks/{w.ids['Set posts']}"
            assert out["undo_url"] == "/home/review"
            date = await w.call(
                "set_item_date",
                item=w.refs["Fence"],
                kind="start",
                value="2027-03-01",
                **SAID,
            )
            assert date["url"] == f"/home/projects/{w.ids['Fence']}"
            place = await w.call("set_place", name="Yard", **SAID)
            assert (place["url"], place["undo_url"]) == (
                f"/home/places/{place['place']['id']}",
                "/home/review",
            )
            party = await w.call("set_party", name="Oak Fence Co", kind="firm", **SAID)
            assert party["url"] == f"/home/people/{party['party']['id']}"
            phase = await w.call("set_phase", name="Phase A", position=0, **SAID)
            assert "url" not in phase
            assert phase["undo_url"] == "/home/review"
