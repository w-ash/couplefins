"""Smoke: an import, its checks, and a second send that adds nothing."""

from httpx import AsyncClient

from tests.integration.api._tokens import create_token
from tests.integration.conftest import setup_and_login

BATCH = {
    "parties": [{"key": "P1", "name": "Pat's Roofing", "kind": "firm"}],
    "places": [{"key": "L1", "name": "Kitchen"}],
    "items": [
        {
            "key": "J1",
            "type": "project",
            "title": "Roof",
            "status": "Open",
            "owner_person_id": None,
        },
        {
            "key": "T1",
            "type": "task",
            "title": "Get a quote",
            "status": "open",
            "parent": "J1",
            "former_ids": ["AC-1"],
            "doer": "P1",
            "places": ["L1"],
            "dates": [{"kind": "start", "value": "2027-01-05", "source": "email"}],
        },
        {
            "key": "D1",
            "type": "decision",
            "title": "Which roof",
            "status": "On hold",
            "parent": "J1",
        },
        {
            "key": "O1",
            "type": "option",
            "title": "Metal",
            "status": "open",
            "parent": "D1",
        },
    ],
    "links": [{"item": "D1", "blocker": "T1"}],
    "changes": [
        {
            "item": "D1",
            "at": "2026-11-01",
            "field": "outcome",
            "old_value": None,
            "new_value": "Metal roof",
            "why": "Decided at the time",
            "source": "old record",
        }
    ],
}


async def test_import_then_again_adds_nothing(client: AsyncClient) -> None:
    persons, auth = await setup_and_login(client)
    batch = {**BATCH}
    batch["items"] = [dict(i) for i in BATCH["items"]]
    batch["items"][0]["owner_person_id"] = persons[0]["id"]
    batch["items"][2]["owner_person_id"] = persons[1]["id"]
    _, bearer = await create_token(
        client, auth, name="importer", role="importer", expires="7d"
    )
    client.cookies.clear()
    first = await client.post("/api/ext/v1/tracker/import", json=batch, auth=bearer)
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["added"] == {
        "items": 4,
        "links": 1,
        "parties": 1,
        "places": 1,
        "changes": 1,
    }
    assert set(body["refs"]) == {"J1", "T1", "D1", "O1"}
    second = await client.post("/api/ext/v1/tracker/import", json=batch, auth=bearer)
    assert second.json()["added"] == dict.fromkeys(body["added"], 0)
    assert second.json()["refs"] == body["refs"]
    checks = (await client.get("/api/ext/v1/tracker/checks", auth=bearer)).json()
    assert checks["passed"] is True, checks
    assert checks["counts"]["task"] == {"open": 1}
    assert checks["former_ids"] == {"AC-1": body["refs"]["T1"]}
    assert checks["links"] == [
        {"item": body["refs"]["D1"], "blocker": body["refs"]["T1"]}
    ]


async def test_a_later_batch_names_records_from_an_earlier_one(
    client: AsyncClient,
) -> None:
    persons, auth = await setup_and_login(client)
    first = {
        "items": [
            {
                "key": "J9",
                "type": "project",
                "title": "Fence",
                "status": "open",
                "owner_person_id": persons[0]["id"],
            },
        ],
        "parties": [{"key": "P9", "name": "A fencer", "kind": "firm"}],
    }
    second = {
        "items": [
            {
                "key": "T9",
                "type": "task",
                "title": "Set posts",
                "status": "open",
                "parent": "J9",
                "doer": "P9",
            },
        ],
    }
    _, bearer = await create_token(
        client, auth, name="importer", role="importer", expires="7d"
    )
    client.cookies.clear()
    assert (
        await client.post("/api/ext/v1/tracker/import", json=first, auth=bearer)
    ).status_code == 200
    later = await client.post("/api/ext/v1/tracker/import", json=second, auth=bearer)
    assert later.status_code == 200, later.text
    assert later.json()["added"]["items"] == 1


async def test_a_change_dated_by_day_reads_back_on_the_first_view(
    client: AsyncClient,
) -> None:
    persons, auth = await setup_and_login(client)
    batch = {
        "items": [
            {
                "key": "J7",
                "type": "project",
                "title": "Gate",
                "status": "open",
                "owner_person_id": persons[0]["id"],
            },
        ],
        "changes": [
            {
                "item": "J7",
                "at": "2026-03-01",
                "field": "status",
                "old_value": None,
                "new_value": "open",
                "why": "Opened then",
            },
            {
                "item": "J7",
                "at": "2026-03-02T09:00:00",
                "field": "title",
                "old_value": None,
                "new_value": "Gate",
                "why": "Named then",
            },
        ],
    }
    _, bearer = await create_token(
        client, auth, name="importer", role="importer", expires="7d"
    )
    imported = await client.post("/api/ext/v1/tracker/import", json=batch, auth=bearer)
    assert imported.status_code == 200, imported.text
    history = (
        await client.get(
            f"/api/v1/work/records/{(await client.get('/api/v1/work/tracker', auth=auth)).json()['items'][0]['id']}/history",
            auth=auth,
        )
    ).json()
    assert {h["at"][:10] for h in history} >= {"2026-03-01", "2026-03-02"}
    assert all(h["at"].endswith("+00:00") or h["at"].endswith("Z") for h in history)
    assert (await client.get("/api/v1/work/tracker", auth=auth)).status_code == 200
