"""v1.19.1: the whole-release review's findings, each reproduced before its fix."""

from typing import Any

import pytest

from src.domain.service_tokens import ROLES, RoleSpec
from tests.integration.api._tokens import create_token
from tests.integration.conftest import ALICE_PASSWORD, login_as_bob
from tests.integration.home.test_agent_face import mcp_app
from tests.integration.home.test_agent_phases import SAID, World, _world


async def _writes(w: World) -> Any:
    return await w.client.get("/api/v1/home/agent-changes", auth=w.auth)


async def test_a_renamed_place_keeps_the_review_list_and_first_view() -> None:
    """An agent puts an item at a place, then renames the place: the review list and
    the first view look the place up by its old name."""
    async with mcp_app() as client:
        w = await _world(client)
        await w.call("set_work_place", name="Yard", **SAID)
        await w.call("add_work_place", item=w.refs["Set posts"], place="Yard", **SAID)
        await w.call("set_work_place", place="Yard", name="Lawn", **SAID)
        review = await _writes(w)
        first = await client.get("/api/v1/home", auth=w.auth)
        assert review.status_code == 200
        assert first.status_code == 200


async def test_undo_of_an_ended_place_brings_back_that_place_not_its_namesake() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await w.call("set_work_place", name="Yard", **SAID)
        await w.call("add_work_place", item=w.refs["Set posts"], place="Yard", **SAID)
        old_yard = (await w.item("Set posts"))["place_ids"]
        await w.call("end_work_place", item=w.refs["Set posts"], place="Yard", **SAID)
        await w.call("set_work_place", place="Yard", name="Old yard", **SAID)
        await w.call("set_work_place", name="Yard", **SAID)
        writes = (await _writes(w)).json()
        ended = next(
            x
            for x in writes
            if any(
                c["field"] == "place" and c["new_value"] is None for c in x["changes"]
            )
        )
        r = await client.post(f"/api/v1/home/changes/{ended['id']}/undo", auth=w.auth)
        assert r.json()["undone"] is True
        now = (await w.item("Set posts"))["place_ids"]
        assert now == old_yard


async def test_a_batch_that_changed_a_phase_field_twice_undoes() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await w.call("set_work_phase", name="Phase A", position=1, **SAID)
        await w.call(
            "apply_work_batch",
            changes=[
                {"kind": "set_work_phase", "phase": "Phase A", "position": 5},
                {"kind": "set_work_phase", "phase": "Phase A", "position": 7},
            ],
            **SAID,
        )
        write = next(
            x
            for x in (await _writes(w)).json()
            if [c["field"] for c in x["changes"]].count("position") == 2
        )
        r = await client.post(f"/api/v1/home/changes/{write['id']}/undo", auth=w.auth)
        assert r.json()["undone"] is True


async def test_a_retired_role_reaches_no_route_not_even_its_own_record(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A live importer token (made by the old app after 0030 ran) on the new code."""
    monkeypatch.setitem(
        ROLES,
        "importer",
        RoleSpec(name="importer", description="old", scopes=("import:write",)),
    )
    async with mcp_app() as client:
        w = await _world(client)
        _, bearer = await create_token(client, w.auth, name="imp", role="importer")
        monkeypatch.delitem(ROLES, "importer")
        own = await client.get("/api/ext/v1/token", auth=bearer)
        export = await client.get("/api/ext/v1/tracker/export", auth=bearer)
        mcp = (await client.post("/mcp", json={}, auth=bearer)).status_code
        create = await client.post(
            "/api/v1/tokens",
            json={
                "current_password": ALICE_PASSWORD,
                "name": "imp2",
                "role": "importer",
            },
            auth=w.auth,
        )
        assert own.status_code == 403
        assert export.status_code == 403
        assert mcp == 401
        assert create.status_code == 422


async def test_other_person_cannot_undo_an_agent_date_on_an_item_they_do_not_review() -> (
    None
):
    async with mcp_app() as client:
        w = await _world(client)
        await w.call(
            "set_work_date", item=w.refs["Set posts"], kind="start",
            value="2027-02-01", **SAID,
        )  # fmt: skip
        bob = await login_as_bob(client)
        bob_list = (await client.get("/api/v1/home/agent-changes", auth=bob)).json()
        assert bob_list == []
        write = next(
            x for x in (await _writes(w)).json()
            if any(c["field"] == "start" for c in x["changes"])
        )  # fmt: skip
        r = await client.post(f"/api/v1/home/changes/{write['id']}/undo", auth=bob)
        assert r.status_code == 403
        r = await client.post(f"/api/v1/home/changes/{write['id']}/undo", auth=w.writer)
        assert r.status_code in {401, 403}


async def test_undo_of_an_ended_place_after_a_rename_restores_it() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await w.call("set_work_place", name="Yard", **SAID)
        await w.call("add_work_place", item=w.refs["Set posts"], place="Yard", **SAID)
        before = (await w.item("Set posts"))["place_ids"]
        await w.call("end_work_place", item=w.refs["Set posts"], place="Yard", **SAID)
        await w.call("set_work_place", place="Yard", name="Lawn", **SAID)
        ended = next(
            x
            for x in (await _writes(w)).json()
            if any(
                c["field"] == "place" and c["new_value"] is None for c in x["changes"]
            )
        )
        r = await client.post(f"/api/v1/home/changes/{ended['id']}/undo", auth=w.auth)
        after = (await w.item("Set posts"))["place_ids"]
        assert r.json()["undone"] is True
        assert after == before
