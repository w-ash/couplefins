"""v1.17.4: the sync role, and the version and export routes for the read-only copy."""

from typing import Any
from uuid import UUID

from httpx import AsyncClient
import pytest
from sqlalchemy import event

from src.application.runner import execute_use_case
from src.application.use_cases.work.agent_writes import agent_update_item
from src.infrastructure.events.tracker_version import tracker_version
from src.infrastructure.persistence.database.db_connection import _get_engine
from tests.fixtures.factories import make_agent_context, make_person
from tests.integration.api._tokens import Bearer, create_token, effective_routes
from tests.integration.work._work import WorkApi, sync_token

ITEM_KEYS = [
    "ref", "former_ids", "title", "type", "status", "state", "flags", "owner", "parent",
    "blocked_by", "places", "doer", "waiting_on", "asked_on", "expect_by", "target",
    "firm_due", "firm_due_set_by", "miss_cost", "lead_time_days", "start", "finish",
    "booked", "started", "starts_after", "forecast", "health", "undated", "decide_by",
    "area", "area_key", "shared_with", "pick", "decided_by", "outcome", "merged_into",
    "notes", "created_at",
]  # fmt: skip
CHANGE_KEYS = [
    "id", "at", "actor_kind", "person_id", "for_person_id", "token_name", "role",
    "agent_label", "channel", "record_table", "record_id", "field", "value_read",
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
    work: WorkApi,
) -> None:
    from src.interface.api.app import create_app

    bearer = await sync_token(work)
    work.client.cookies.clear()
    assert (
        await work.client.get("/api/ext/v1/tracker/version", auth=bearer)
    ).status_code == 200
    assert (
        await work.client.get("/api/ext/v1/tracker/export", auth=bearer)
    ).status_code == 200
    assert (
        await work.client.post("/api/ext/v1/tracker/import", json={}, auth=bearer)
    ).status_code == 403
    for path, methods, _ in effective_routes(create_app()):
        public = path.startswith(("/api/v1/auth", "/api/v1/health", "/api/v1/persons"))
        if (
            path.startswith("/api/v1/")
            and "GET" in methods
            and "{" not in path
            and not public
        ):
            response = await work.client.get(path, auth=bearer)
            assert response.status_code in {401, 404, 405}, path
        if path.startswith("/api/v1/work") and methods & {"POST", "PATCH", "PUT"}:
            response = await work.client.post(
                path.replace("{", "x").replace("}", ""), json={}, auth=bearer
            )
            assert response.status_code in {401, 404, 405, 422}, path


@pytest.mark.parametrize("role", ["agent-read", "agent-write"])
async def test_an_agent_cannot_read_the_export(work: WorkApi, role: str) -> None:
    """The export holds both people's captures and every held change: an agent, which
    acts for one person, gets 403; open items stay its to read."""
    sync = await sync_token(work)
    _, bearer = await create_token(
        work.client, work.auth, name="agent", role=role, for_person_id=work.alice_id
    )
    captured = await work.client.post(
        "/api/ext/v1/tracker/captures",
        json={
            "person_id": work.bob_id,
            "event_id": "e1",
            "text": "Bob's own thought",
            "at": "2026-12-01T08:00:00Z",
        },
        auth=sync,
    )
    assert captured.status_code == 200, captured.text
    work.client.cookies.clear()
    refused = await work.client.get("/api/ext/v1/tracker/export", auth=bearer)
    assert refused.status_code == 403
    assert "Bob's own thought" not in refused.text
    assert (
        await work.client.get("/api/ext/v1/tracker/open-items", auth=bearer)
    ).status_code == 200
    assert [c["text"] for c in (await _export(work.client, sync))["captures"]] == [
        "Bob's own thought"
    ]


async def test_version_moves_on_edit_and_check_runs_no_query(
    work: WorkApi, count_queries: list[str]
) -> None:
    project = await work.create("project", "Porch")
    bearer = await sync_token(work)
    first = (await work.client.get("/api/ext/v1/tracker/version", auth=bearer)).json()[
        "version"
    ]
    assert first is not None
    count_queries.clear()
    tracker_version.set(first)
    again = await work.client.get("/api/ext/v1/tracker/version", auth=bearer)
    tracker_queries = [q for q in count_queries if "service_tokens" not in q]
    assert tracker_queries == []
    assert again.json()["version"] == first
    await work.client.patch(
        f"/api/v1/work/items/{project}",
        json={"changes": {"title": "Front porch"}, "why": "rename"},
        auth=work.auth,
    )
    moved = (await work.client.get("/api/ext/v1/tracker/version", auth=bearer)).json()[
        "version"
    ]
    assert moved != first
    export = await _export(work.client, bearer)
    assert export["version"] == moved
    assert [i["title"] for i in export["items"]] == ["Front porch"]


async def test_version_names_the_exports_newest_change_after_settle_and_undo(
    work: WorkApi,
) -> None:
    """Settling or undoing saves an old change again; the version still names the
    newest change, as the export does."""
    project = await work.create("project", "Porch")
    task = await work.create("task", "Sand the deck", project)
    bearer = await sync_token(work)
    ctx = make_agent_context(make_person(name="Alice", id=UUID(work.alice_id)))

    async def same() -> None:
        version = await work.client.get("/api/ext/v1/tracker/version", auth=bearer)
        export = await _export(work.client, bearer)
        assert version.json()["version"] == export["version"]

    await execute_use_case(
        agent_update_item, ctx, UUID(task), {"title": "Sand it"}, dry_run=False
    )
    [held] = await work.get("/held")
    settled = await work.post(f"/changes/{held['id']}/settle", {"apply": True})
    assert settled.status_code == 200, settled.text
    await same()
    await execute_use_case(
        agent_update_item, ctx, UUID(task), {"lead_time_days": 2}, dry_run=False
    )
    [applied] = await work.get("/agent-changes")
    undone = await work.post(f"/changes/{applied['id']}/undo", {})
    assert undone.status_code == 200, undone.text
    await same()


async def test_item_record_names_ref_former_ids_and_links_on_one_line(
    work: WorkApi,
) -> None:
    project = await work.create("project", "Porch")
    roofer = (await work.post("/parties", {"name": "A roofer", "kind": "firm"})).json()[
        "id"
    ]
    task = await work.create(
        "task", "Paint", project, doer_party_id=roofer,
        waiting_on_party_id=roofer, asked_on="2027-01-02",
    )  # fmt: skip
    other = await work.create("task", "Sand", project)
    await work.link(task, other)
    await work.set_date(task, "booked", "2027-02-01")
    bearer = await sync_token(work)
    export = await _export(work.client, bearer)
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
    assert by_title["Porch"]["owner"] == {"person_id": work.alice_id, "name": "Alice"}
    assert by_title["Paint"]["owner"] == {"person_id": work.alice_id, "name": "Alice"}
    assert export["captures"] == []
    refs = [i["ref"] for i in export["items"]]
    assert refs == sorted(refs, key=lambda r: int(r[2:]))


async def test_a_person_party_names_its_person(work: WorkApi) -> None:
    project = await work.create("project", "Porch")
    alice = (
        await work.post(
            "/parties",
            {"name": "Alice", "kind": "person", "fields": {"person_id": work.alice_id}},
        )
    ).json()["id"]
    both = (
        await work.post("/parties", {"name": "Alice and Bob", "kind": "group"})
    ).json()["id"]
    bob = (
        await work.post(
            "/parties",
            {
                "name": "Bob",
                "kind": "person",
                "fields": {"person_id": work.bob_id, "member_of_id": both},
            },
        )
    ).json()["id"]
    await work.client.patch(
        f"/api/v1/work/parties/{alice}",
        json={"changes": {"member_of_id": both}, "why": "household"},
        auth=work.auth,
    )
    await work.create("task", "Paint", project, doer_party_id=both)
    bearer = await sync_token(work)
    export = await _export(work.client, bearer)
    paint = next(i for i in export["items"] if i["title"] == "Paint")
    assert sorted(paint["doer"]["person_ids"]) == sorted([work.alice_id, work.bob_id])
    parties = {p["name"]: p for p in export["parties"]}
    assert parties["Bob"]["person_ids"] == [work.bob_id]
    assert parties["Bob"]["member_of"] == {"id": both, "name": "Alice and Bob"}
    _ = bob


async def test_current_records_hold_no_old_values(work: WorkApi) -> None:
    project = await work.create("project", "Porch")
    await work.client.patch(
        f"/api/v1/work/items/{project}",
        json={"changes": {"title": "Front porch"}, "why": "rename"},
        auth=work.auth,
    )
    bearer = await sync_token(work)
    export = await _export(work.client, bearer)
    assert "Porch" not in str(export["items"]).replace("Front porch", "")
    renames = [
        c
        for c in export["changes"]
        if c["field"] == "title" and c["new_value"] == "Front porch"
    ]
    assert [c["old_value"] for c in renames] == ["Porch"]
    assert renames[0]["ref"] == export["items"][0]["ref"]
    assert list(renames[0]) == CHANGE_KEYS
