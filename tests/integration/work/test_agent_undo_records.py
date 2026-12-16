"""v1.19.1: an agent's change to an item's dates, blockers, and places, or to a party,
place, or phase, undoes in one step on the review page."""

from typing import Any

from tests.integration.conftest import CookieAuth, login_as_bob
from tests.integration.work.test_agent_face import mcp_app
from tests.integration.work.test_agent_phases import SAID, World, _world


async def _writes(w: World, auth: CookieAuth | None = None) -> list[dict[str, Any]]:
    response = await w.client.get("/api/v1/work/agent-changes", auth=auth or w.auth)
    return response.json()


async def _write(
    w: World, field: str, auth: CookieAuth | None = None
) -> dict[str, Any]:
    """The newest agent write that changed ``field``."""
    return next(
        x
        for x in await _writes(w, auth)
        if any(c["field"] == field for c in x["changes"])
    )


async def _undo(
    w: World, write: dict[str, Any], auth: CookieAuth | None = None
) -> bool:
    response = await w.client.post(
        f"/api/v1/work/changes/{write['id']}/undo", auth=auth or w.auth
    )
    assert response.status_code == 200, response.text
    return response.json()["undone"]


async def _person_date(w: World, item_id: str, kind: str, value: str) -> None:
    response = await w.client.put(
        f"/api/v1/work/items/{item_id}/dates/{kind}",
        json={"why": "plan", "value": value, "source": "plan"},
        auth=w.auth,
    )
    assert response.status_code == 200, response.text


async def _dates(w: World, title: str) -> dict[str, Any]:
    return {d["kind"]: d for d in (await w.item(title))["dates"]}


class TestDates:
    async def test_a_date_comes_back_with_its_source(self) -> None:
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
            assert (await _dates(w, "Set posts"))["start"]["value"] == "2027-02-01"
            assert await _undo(w, await _write(w, "start")) is True
            back = (await _dates(w, "Set posts"))["start"]
            assert (back["value"], back["source"]) == ("2027-01-04", "plan")
            assert all(
                not any(c["field"] == "start" for c in x["changes"])
                for x in await _writes(w)
            )

    async def test_a_date_changed_since_is_not_undone(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.call(
                "set_work_date",
                item=w.refs["Set posts"],
                kind="booked",
                value="2027-02-01",
                **SAID,
            )
            await _person_date(w, w.ids["Set posts"], "booked", "2027-03-01")
            write = await _write(w, "booked")
            moved = {m["field"]: m["current_value"] for m in write["moved"]}
            assert moved["booked"] == "Mar 1, 2027"
            assert await _undo(w, write) is False
            assert (await _dates(w, "Set posts"))["booked"]["value"] == "2027-03-01"


class TestBlockersAndPlaces:
    async def test_a_blocker_the_agent_added_ends(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.call(
                "add_work_blocker",
                item=w.refs["Hang rails"],
                blocker=w.refs["Set posts"],
                **SAID,
            )
            assert (await w.item("Hang rails"))["blocker_ids"] == [w.ids["Set posts"]]
            assert await _undo(w, await _write(w, "blocked_by")) is True
            assert (await w.item("Hang rails"))["blocker_ids"] == []

    async def test_a_place_the_agent_put_an_item_at_ends(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.call("set_work_place", name="Yard", **SAID)
            await w.call(
                "add_work_place", item=w.refs["Set posts"], place="Yard", **SAID
            )
            assert len((await w.item("Set posts"))["place_ids"]) == 1
            assert await _undo(w, await _write(w, "place")) is True
            assert (await w.item("Set posts"))["place_ids"] == []


class TestRecords:
    async def test_a_partys_change_comes_back_and_either_person_undoes_it(
        self,
    ) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.call(
                "set_work_party", name="Oak Fence Co", kind="firm", trade="Fencing",
                **SAID,
            )  # fmt: skip
            added = await _write(w, "kind")
            assert added["undoable"] is False
            assert await _undo(w, added) is False
            await w.call("set_work_party", party="Oak Fence Co", trade="Gates", **SAID)
            bob = await login_as_bob(client)
            changed = next(
                x
                for x in await _writes(w, bob)
                if [c["field"] for c in x["changes"]] == ["trade"]
            )
            assert changed["undoable"] is True
            assert await _undo(w, changed, bob) is True
            party = next(
                p
                for p in (await client.get("/api/v1/work/tracker", auth=w.auth)).json()[
                    "parties"
                ]
                if p["name"] == "Oak Fence Co"
            )
            assert party["trade"] == "Fencing"

    async def test_a_phases_change_comes_back(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.call(
                "set_work_phase", name="Phase A", position=0, ends_on="2027-04-30",
                **SAID,
            )  # fmt: skip
            await w.call(
                "set_work_phase", phase="Phase A", position=3, ends_on=None, **SAID
            )
            write = await _write(w, "position")
            assert await _undo(w, write) is True
            [phase] = await w.phases()
            assert (phase["position"], phase["ends_on"]) == (0, "2027-04-30")
