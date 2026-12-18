"""v1.17.4: the sync role, and the version and export routes for the read-only copy."""

from typing import Any
from uuid import UUID

from httpx import AsyncClient
import pytest
from sqlalchemy import event

from src.application.runner import execute_use_case
from src.application.use_cases.home.agent_writes import agent_update_item
from src.infrastructure.events.home_version import home_version
from src.infrastructure.persistence.database.db_connection import _get_engine
from tests.fixtures.factories import make_agent_context, make_person
from tests.integration.api._tokens import Bearer, create_token, effective_routes
from tests.integration.home._home import HomeApi, sync_token

ITEM_KEYS = [
    "ref", "former_ids", "title", "type", "status", "state", "flags", "owner", "parent",
    "blocked_by", "places", "doer", "waiting_on", "asked_on", "expect_by", "target",
    "firm_due", "firm_due_set_by", "miss_cost", "lead_time_days", "start", "finish",
    "booked", "started", "starts_after", "forecast", "health", "undated", "decide_by",
    "area", "area_key", "shared_with", "pick", "decided_by", "outcome", "merged_into",
    "phase", "priority", "position", "notes", "created_at",
]  # fmt: skip
CHANGE_KEYS = [
    "id", "at", "actor_kind", "person_id", "for_person_id", "token_name", "role",
    "agent_label", "channel", "record_kind", "record_id", "field", "value_read",
    "old_value", "new_value", "why", "source", "state", "reverses_change_id", "ref",
]  # fmt: skip


async def _export(client: AsyncClient, bearer: Bearer) -> dict[str, Any]:
    response = await client.get("/api/ext/v1/tracker/export", auth=bearer)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def count_queries() -> list[str]:
    seen: list[str] = []
    engine = _get_engine().sync_engine

    def before(_conn, _cursor, statement, *_args) -> None:
        seen.append(statement)

    event.listen(engine, "before_cursor_execute", before)
    yield seen
    event.remove(engine, "before_cursor_execute", before)


async def test_sync_token_reads_version_and_export_and_nothing_else(
    home: HomeApi,
) -> None:
    from src.interface.api.app import create_app

    bearer = await sync_token(home)
    home.client.cookies.clear()
    assert (
        await home.client.get("/api/ext/v1/tracker/version", auth=bearer)
    ).status_code == 200
    assert (
        await home.client.get("/api/ext/v1/tracker/export", auth=bearer)
    ).status_code == 200
    for path, methods, _ in effective_routes(create_app()):
        public = path.startswith(("/api/v1/auth", "/api/v1/health", "/api/v1/persons"))
        if (
            path.startswith("/api/v1/")
            and "GET" in methods
            and "{" not in path
            and not public
        ):
            response = await home.client.get(path, auth=bearer)
            assert response.status_code in {401, 404, 405}, path
        if path.startswith("/api/v1/home") and methods & {"POST", "PATCH", "PUT"}:
            response = await home.client.post(
                path.replace("{", "x").replace("}", ""), json={}, auth=bearer
            )
            assert response.status_code in {401, 404, 405, 422}, path


@pytest.mark.parametrize("role", ["agent-read", "agent-write"])
async def test_an_agent_cannot_read_the_export(home: HomeApi, role: str) -> None:
    """The export holds both people's captures and every held change: an agent, which
    acts for one person, gets 403; open items stay its to read."""
    sync = await sync_token(home)
    _, bearer = await create_token(
        home.client, home.auth, name="agent", role=role, for_person_id=home.alice_id
    )
    captured = await home.client.post(
        "/api/ext/v1/tracker/captures",
        json={
            "person_id": home.bob_id,
            "event_id": "e1",
            "text": "Bob's own thought",
            "at": "2026-12-01T08:00:00Z",
        },
        auth=sync,
    )
    assert captured.status_code == 200, captured.text
    home.client.cookies.clear()
    refused = await home.client.get("/api/ext/v1/tracker/export", auth=bearer)
    assert refused.status_code == 403
    assert "Bob's own thought" not in refused.text
    assert (
        await home.client.get("/api/ext/v1/tracker/open-items", auth=bearer)
    ).status_code == 200
    assert [c["text"] for c in (await _export(home.client, sync))["captures"]] == [
        "Bob's own thought"
    ]


async def test_version_moves_on_edit_and_check_runs_no_query(
    home: HomeApi, count_queries: list[str]
) -> None:
    project = await home.create("project", "Porch")
    bearer = await sync_token(home)
    first = (await home.client.get("/api/ext/v1/tracker/version", auth=bearer)).json()[
        "version"
    ]
    assert first is not None
    count_queries.clear()
    home_version.set(first)
    again = await home.client.get("/api/ext/v1/tracker/version", auth=bearer)
    home_queries = [q for q in count_queries if "service_tokens" not in q]
    assert home_queries == []
    assert again.json()["version"] == first
    await home.client.patch(
        f"/api/v1/home/items/{project}",
        json={"changes": {"title": "Front porch"}, "why": "rename"},
        auth=home.auth,
    )
    moved = (await home.client.get("/api/ext/v1/tracker/version", auth=bearer)).json()[
        "version"
    ]
    assert moved != first
    export = await _export(home.client, bearer)
    assert export["version"] == moved
    assert [i["title"] for i in export["items"]] == ["Front porch"]


async def test_version_names_the_exports_newest_change_after_an_undo(
    home: HomeApi,
) -> None:
    """Undoing saves an old change again; the version still names the newest change,
    as the export does."""
    project = await home.create("project", "Porch")
    task = await home.create("task", "Sand the deck", project)
    bearer = await sync_token(home)
    ctx = make_agent_context(make_person(name="Alice", id=UUID(home.alice_id)))

    async def same() -> None:
        version = await home.client.get("/api/ext/v1/tracker/version", auth=bearer)
        export = await _export(home.client, bearer)
        assert version.json()["version"] == export["version"]

    await execute_use_case(agent_update_item, ctx, UUID(task), {"lead_time_days": 2})
    await same()
    [applied] = await home.get("/agent-changes")
    undone = await home.post(f"/changes/{applied['id']}/undo", {})
    assert undone.status_code == 200, undone.text
    await same()


async def test_item_record_names_ref_former_ids_and_links_on_one_line(
    home: HomeApi,
) -> None:
    project = await home.create("project", "Porch")
    roofer = (await home.post("/parties", {"name": "A roofer", "kind": "firm"})).json()[
        "id"
    ]
    task = await home.create(
        "task", "Paint", project, doer_party_id=roofer,
        waiting_on_party_id=roofer, asked_on="2027-01-02",
    )  # fmt: skip
    other = await home.create("task", "Sand", project)
    await home.add_blocker(task, other)
    await home.set_date(task, "booked", "2027-02-01")
    bearer = await sync_token(home)
    export = await _export(home.client, bearer)
    by_title = {i["title"]: i for i in export["items"]}
    paint = by_title["Paint"]
    assert list(paint) == ITEM_KEYS
    assert paint["parent"] == {"ref": by_title["Porch"]["ref"], "name": "Porch"}
    assert paint["blocked_by"] == [{"ref": by_title["Sand"]["ref"], "name": "Sand"}]
    assert paint["doer"] == {"id": roofer, "name": "A roofer", "person_ids": []}
    assert paint["waiting_on"]["name"] == "A roofer"
    assert paint["asked_on"] == "2027-01-02"
    assert paint["booked"]["value"] == "2027-02-01"
    assert paint["booked"]["source"] == "email"
    for key in ("start", "finish", "started", "expect_by", "target", "firm_due"):
        assert paint[key] is None
    assert by_title["Porch"]["owner"] == {"person_id": home.alice_id, "name": "Alice"}
    assert by_title["Paint"]["owner"] == {"person_id": home.alice_id, "name": "Alice"}
    assert export["captures"] == []
    refs = [i["ref"] for i in export["items"]]
    assert refs == sorted(refs, key=lambda r: int(r[2:]))


async def test_a_person_party_names_its_person(home: HomeApi) -> None:
    project = await home.create("project", "Porch")
    alice = (
        await home.post(
            "/parties",
            {"name": "Alice", "kind": "person", "fields": {"person_id": home.alice_id}},
        )
    ).json()["id"]
    both = (
        await home.post("/parties", {"name": "Alice and Bob", "kind": "group"})
    ).json()["id"]
    bob = (
        await home.post(
            "/parties",
            {
                "name": "Bob",
                "kind": "person",
                "fields": {"person_id": home.bob_id, "member_of_id": both},
            },
        )
    ).json()["id"]
    await home.client.patch(
        f"/api/v1/home/parties/{alice}",
        json={"changes": {"member_of_id": both}, "why": "household"},
        auth=home.auth,
    )
    await home.create("task", "Paint", project, doer_party_id=both)
    bearer = await sync_token(home)
    export = await _export(home.client, bearer)
    paint = next(i for i in export["items"] if i["title"] == "Paint")
    assert sorted(paint["doer"]["person_ids"]) == sorted([home.alice_id, home.bob_id])
    parties = {p["name"]: p for p in export["parties"]}
    assert parties["Bob"]["person_ids"] == [home.bob_id]
    assert parties["Bob"]["member_of"] == {"id": both, "name": "Alice and Bob"}
    _ = bob


async def test_current_records_hold_no_old_values(home: HomeApi) -> None:
    project = await home.create("project", "Porch")
    await home.client.patch(
        f"/api/v1/home/items/{project}",
        json={"changes": {"title": "Front porch"}, "why": "rename"},
        auth=home.auth,
    )
    bearer = await sync_token(home)
    export = await _export(home.client, bearer)
    assert "Porch" not in str(export["items"]).replace("Front porch", "")
    renames = [
        c
        for c in export["changes"]
        if c["field"] == "title" and c["new_value"] == "Front porch"
    ]
    assert [c["old_value"] for c in renames] == ["Porch"]
    assert renames[0]["ref"] == export["items"][0]["ref"]
    assert list(renames[0]) == CHANGE_KEYS
