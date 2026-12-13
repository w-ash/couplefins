"""``TRACKER__OPEN``: while off, every tracker write but the import refuses with 409
TRACKER_CLOSED and a plain message; while on, writes apply."""

from collections.abc import Callable
from typing import Any
from uuid import uuid4

from httpx import Response
import pytest

from src.application.chat.tracker_tools import handle_update_work_item
from src.domain.exceptions import TrackerClosedError
from src.interface.api.app import create_app
from tests.integration.api._tokens import effective_routes
from tests.integration.conftest import CookieAuth, login_as_bob
from tests.integration.work._work import (
    WHY,
    WorkApi,
    chat_as_alice,
    confirm,
    error_code,
    importer_token,
    read_checks,
    send_import,
)

WORK = "/api/v1/work"


async def _records(work: WorkApi) -> dict[str, str]:
    """One of each record, made while the tracker is open."""
    project = await work.create("project", "Fence")
    shed = await work.create("project", "Shed")
    task = await work.create("task", "Set posts", project)
    other = await work.create("task", "Hang rails", project)
    decision = await work.create(
        "decision", "Which wood", project, decided_by=work.bob_id
    )
    option = await work.create("option", "Oak", decision)
    link = (await work.link(other, task)).json()
    party = await work.post("/parties", {"name": "Bob's Fencing", "kind": "firm"})
    place = await work.post("/places", {"name": "Back garden"})
    return {
        "project": project,
        "shed": shed,
        "task": task,
        "other": other,
        "decision": decision,
        "option": option,
        "link": link,
        "party": party.json()["id"],
        "place": place.json()["id"],
    }


# Every write route under /api/v1/work, with a path and body that would apply.
WRITES: dict[
    tuple[str, str], Callable[[dict[str, str]], tuple[str, dict[str, Any]]]
] = {
    ("POST", "/work/priority-lists"): lambda r: (
        "/priority-lists",
        {"steps": [{"text": "Fence first", "item_ids": [r["project"]]}]},
    ),
    ("POST", "/work/items"): lambda r: (
        "/items",
        {"type": "task", "title": "Paint", "parent_id": r["project"]},
    ),
    ("PATCH", "/work/items/{item_id}"): lambda r: (
        f"/items/{r['task']}",
        {"changes": {"title": "Set the posts"}},
    ),
    ("POST", "/work/items/{item_id}/undo-done"): lambda r: (
        f"/items/{r['task']}/undo-done",
        {},
    ),
    ("POST", "/work/items/{item_id}/move"): lambda r: (
        f"/items/{r['task']}/move",
        {"type": "task", "parent_id": r["shed"]},
    ),
    ("POST", "/work/items/{item_id}/merge"): lambda r: (
        f"/items/{r['other']}/merge",
        {"into_id": r["task"]},
    ),
    ("POST", "/work/items/{item_id}/links"): lambda r: (
        f"/items/{r['decision']}/links",
        {"blocker_id": r["task"]},
    ),
    ("POST", "/work/links/{link_id}/end"): lambda r: (
        f"/links/{r['link']}/end",
        {"blocker_id": r["task"]},
    ),
    ("PUT", "/work/items/{item_id}/dates/{kind}"): lambda r: (
        f"/items/{r['task']}/dates/start",
        {"value": "2027-01-04", "source": "email"},
    ),
    ("POST", "/work/items/{item_id}/places"): lambda r: (
        f"/items/{r['task']}/places",
        {"place_id": r["place"]},
    ),
    ("POST", "/work/items/{item_id}/places/end"): lambda r: (
        f"/items/{r['task']}/places/end",
        {"place_id": r["place"]},
    ),
    ("POST", "/work/decisions/{decision_id}/choose"): lambda r: (
        f"/decisions/{r['decision']}/choose",
        {"option_ids": [r["option"]]},
    ),
    ("POST", "/work/decisions/{decision_id}/confirm"): lambda r: (
        f"/decisions/{r['decision']}/confirm",
        {},
    ),
    ("POST", "/work/decisions/{decision_id}/reopen"): lambda r: (
        f"/decisions/{r['decision']}/reopen",
        {},
    ),
    ("POST", "/work/parties"): lambda _: (
        "/parties",
        {"name": "Alice's Joiner", "kind": "person"},
    ),
    ("PATCH", "/work/parties/{party_id}"): lambda r: (
        f"/parties/{r['party']}",
        {"changes": {"trade": "fencer"}},
    ),
    ("POST", "/work/changes/{change_id}/settle"): lambda _: (
        f"/changes/{uuid4()}/settle",
        {"apply": True},
    ),
    ("POST", "/work/changes/{change_id}/undo"): lambda _: (
        f"/changes/{uuid4()}/undo",
        {},
    ),
    ("POST", "/work/captures/{capture_id}/file"): lambda _: (
        f"/captures/{uuid4()}/file",
        {"title": "A capture"},
    ),
    ("POST", "/work/captures/{capture_id}/dismiss"): lambda _: (
        f"/captures/{uuid4()}/dismiss",
        {"reason": "not needed"},
    ),
    ("POST", "/work/places"): lambda _: ("/places", {"name": "Front garden"}),
    ("PATCH", "/work/places/{place_id}"): lambda r: (
        f"/places/{r['place']}",
        {"changes": {"area_key": "garden"}},
    ),
    ("POST", "/work/review/yes-to-all"): lambda _: (
        "/review/yes-to-all",
        {"token_name": "checker"},
    ),
}


async def _send(
    work: WorkApi,
    method: str,
    path: str,
    body: dict[str, Any],
    auth: CookieAuth | None = None,
) -> Response:
    return await work.client.request(
        method, f"{WORK}{path}", json={"why": WHY, **body}, auth=auth or work.auth
    )


def test_every_work_write_route_is_covered() -> None:
    routes = {
        (method, path.removeprefix("/api/v1"))
        for path, methods, _ in effective_routes(create_app())
        if path.startswith(f"{WORK}/")
        for method in methods
        if method not in {"GET", "HEAD"}
    }
    assert routes == set(WRITES)


async def test_closed_tracker_refuses_every_write(
    work: WorkApi, set_tracker_open: Callable[[bool], None]
) -> None:
    records = await _records(work)
    before = await work.tracker()
    set_tracker_open(False)

    for (method, _), build in WRITES.items():
        path, body = build(records)
        response = await _send(work, method, path, body)
        assert response.status_code == 409, (path, response.text)
        assert error_code(response) == "TRACKER_CLOSED"
        assert "closed for the moment" in response.json()["error"]["message"]

    after = await work.tracker()
    assert after["items"] == before["items"]
    assert after["parties"] == before["parties"]
    assert await work.get("/priority-lists") == []


async def test_closed_tracker_refuses_a_chat_write(
    work: WorkApi, set_tracker_open: Callable[[bool], None]
) -> None:
    ref = await work.ref(await work.create("project", "Fence"))
    ctx = await chat_as_alice()
    set_tracker_open(False)
    proposal = await handle_update_work_item(
        {"item": ref, "title": "Gate", "why": "Asked"}, ctx
    )

    with pytest.raises(TrackerClosedError, match="closed for the moment"):
        await confirm(proposal, ctx).run()

    assert [i["title"] for i in (await work.items()).values()] == ["Fence"]


async def test_closed_tracker_still_takes_the_import(
    work: WorkApi, set_tracker_open: Callable[[bool], None]
) -> None:
    set_tracker_open(False)
    bearer = await importer_token(work)

    response = await send_import(
        work.client,
        bearer,
        {
            "items": [
                {
                    "key": "J1",
                    "type": "project",
                    "title": "Fence",
                    "status": "proposed",
                }
            ]
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["added"]["items"] == 1


async def test_open_tracker_applies_every_write(
    work: WorkApi, set_tracker_open: Callable[[bool], None]
) -> None:
    set_tracker_open(True)
    records = await _records(work)
    bob = await login_as_bob(work.client)

    for (method, route), build in WRITES.items():
        if route.startswith(("/work/changes/", "/work/captures/", "/work/review/")):
            continue  # these need an agent's change or a capture (test_agent_face, test_notices, test_agent_rework)
        path, body = build(records)
        # Bob confirms the decision Alice chose, as its decider.
        auth = bob if route.endswith("/confirm") else None
        response = await _send(work, method, path, body, auth)
        assert response.status_code in {200, 201}, (path, response.text)


async def test_open_tracker_refuses_the_import(work: WorkApi) -> None:
    """Once the tracker is open, people and agents own it: the import is refused."""
    bearer = await importer_token(work)

    response = await work.client.post(
        "/api/ext/v1/tracker/import",
        json={"items": [{"key": "J1", "type": "project", "title": "Fence",
                         "status": "proposed", "notes": "the importer wrote this"}]},
        auth=bearer,
    )  # fmt: skip

    assert response.status_code == 409, response.text
    assert error_code(response) == "TRACKER_OPEN"
    assert (await read_checks(work.client, bearer))["counts"] == {}
