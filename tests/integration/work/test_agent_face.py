"""v1.17.3: the remote MCP endpoint, agent roles, tiers, held changes, stale writes, undo."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
import json
from operator import itemgetter
from uuid import uuid4

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import pytest
from structlog.testing import capture_logs

from src.interface.api.app import create_app
from tests.integration.api._tokens import (
    OWN_PASSWORD,
    Bearer,
    create_token,
    create_token_at,
    days_ago,
)
from tests.integration.conftest import (
    CookieAuth,
    app_client,
    login_as_bob,
    setup_and_login,
)

MODERN = "2026-07-28"
NOW = datetime.now(UTC).isoformat()


@asynccontextmanager
async def mcp_app() -> AsyncGenerator[AsyncClient]:
    """A client for the app with the MCP endpoint's lifespan running.

    A context manager, not a fixture: the endpoint's task group must be entered and
    left in the same task.
    """
    holder: dict[str, FastAPI] = {}

    def keep(app: FastAPI) -> None:
        holder["app"] = app

    async with app_client(keep) as ac, holder["app"].state.remote_mcp.lifespan():
        yield ac


async def rpc(
    client: AsyncClient, auth: Bearer | None, method: str, params: dict | None = None
) -> dict:
    response = await client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": method,
            "params": {
                **(params or {}),
                "_meta": {
                    "io.modelcontextprotocol/protocolVersion": MODERN,
                    "io.modelcontextprotocol/clientCapabilities": {},
                },
            },
        },
        headers={
            "MCP-Protocol-Version": MODERN,
            "Mcp-Method": method,
            **(
                {"Mcp-Name": str((params or {})["name"])}
                if method == "tools/call"
                else {}
            ),
            "Accept": "application/json, text/event-stream",
        },
        auth=auth,
    )
    assert response.status_code == 200, response.text
    return response.json()


async def call(
    client: AsyncClient, auth: Bearer, tool: str, **arguments: object
) -> dict:
    body = await rpc(client, auth, "tools/call", {"name": tool, "arguments": arguments})
    result = body["result"]
    payload = json.loads(result["content"][0]["text"])
    if result.get("isError"):
        return {"error": payload["error"]["message"], "code": payload["error"]["code"]}
    return payload


async def agent_token(
    client: AsyncClient,
    auth: CookieAuth,
    person_id: str,
    *,
    write: bool,
    name: str = "checker",
) -> Bearer:
    _, bearer = await create_token(
        client,
        auth,
        name=name,
        role="agent-write" if write else "agent-read",
        for_person_id=person_id,
    )
    return bearer


async def test_smoke_lists_tools_by_scope() -> None:
    async with mcp_app() as mcp_client:
        persons, auth = await setup_and_login(mcp_client)
        reader = await agent_token(
            mcp_client, auth, persons[0]["id"], write=False, name="reader"
        )
        writer = await agent_token(
            mcp_client, auth, persons[0]["id"], write=True, name="writer"
        )
        mcp_client.cookies.clear()
        read_tools = {
            t["name"]
            for t in (await rpc(mcp_client, reader, "tools/list"))["result"]["tools"]
        }
        assert read_tools == {
            "search_work",
            "get_work_item",
            "list_captures",
            "list_work_phases",
        }
        all_tools = {
            t["name"]
            for t in (await rpc(mcp_client, writer, "tools/list"))["result"]["tools"]
        }
        assert {
            "update_work_item",
            "add_work_item",
            "set_work_date",
            "add_work_blocker",
            "file_capture",
        } <= all_tools


async def _project_with_task(
    client: AsyncClient, auth: CookieAuth, owner: str
) -> tuple[str, str]:
    project = await client.post(
        "/api/v1/work/items",
        json={
            "type": "project",
            "title": "Shed",
            "why": "start",
            "fields": {"owner_person_id": owner},
        },
        auth=auth,
    )
    assert project.status_code == 201, project.text
    task = await client.post(
        "/api/v1/work/items",
        json={
            "type": "task",
            "title": "Level the base",
            "parent_id": project.json(),
            "why": "plan",
        },
        auth=auth,
    )
    assert task.status_code == 201, task.text
    return project.json(), task.json()


async def _ref(client: AsyncClient, auth: Bearer, title: str) -> str:
    found = await call(client, auth, "search_work", query=title)
    return next(i["ref"] for i in found["items"] if i["title"] == title)


async def _history(client: AsyncClient, auth: CookieAuth, record_id: str) -> list[dict]:
    return (
        await client.get(f"/api/v1/work/records/{record_id}/history", auth=auth)
    ).json()


async def _item(client: AsyncClient, auth: CookieAuth, item_id: str) -> dict:
    tracker = (await client.get("/api/v1/work/tracker", auth=auth)).json()
    return next(i for i in tracker["items"] if i["id"] == item_id)


async def test_handshake_era_clients_are_served() -> None:
    """Claude's clients speak the 2025 handshake revisions; the endpoint serves both."""
    async with mcp_app() as client:
        persons, auth = await setup_and_login(client)
        reader = await agent_token(client, auth, persons[0]["id"], write=False)
        client.cookies.clear()
        headers = {
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": "2025-11-25",
        }
        init = await client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1"},
                },
            },
            headers=headers,
            auth=reader,
        )
        assert init.status_code == 200, init.text
        listed = await client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            headers=headers,
            auth=reader,
        )
        assert listed.status_code == 200, listed.text
        assert {t["name"] for t in listed.json()["result"]["tools"]} == {
            "search_work",
            "get_work_item",
            "list_captures",
            "list_work_phases",
        }


class TestAgentRoles:
    async def test_read_only_token_cannot_write(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            await _project_with_task(client, auth, persons[0]["id"])
            reader = await agent_token(client, auth, persons[0]["id"], write=False)
            ref = await _ref(client, reader, "Level the base")
            result = await call(
                client,
                reader,
                "update_work_item",
                item=ref,
                changes={"status": "done"},
                why="done",
                source="photo",
                dry_run=False,
            )
            assert "tracker:write" in result["error"]

    async def test_agent_token_is_refused_on_finance_and_api_v1(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            reader = await agent_token(client, auth, persons[0]["id"], write=False)
            client.cookies.clear()
            assert (
                await client.get("/api/v1/settings/accounts", auth=reader)
            ).status_code == 401
            imported = await client.post(
                "/api/ext/v1/tracker/import", json={}, auth=reader
            )
            assert imported.status_code == 403

    @pytest.mark.parametrize("role", ["agent-read", "agent-write"])
    async def test_agent_token_needs_a_person(self, role: str) -> None:
        async with mcp_app() as client:
            _, auth = await setup_and_login(client)
            no_person = await client.post(
                "/api/v1/tokens",
                json={**OWN_PASSWORD, "name": "x", "role": role},
                auth=auth,
            )
            assert no_person.status_code == 422
            assert "acts for one person" in no_person.text

    @pytest.mark.parametrize(
        ("tool", "arguments"),
        [
            ("update_work_item", {"changes": {"status": "done"}}),
            ("add_work_item", {"type": "task", "title": "New"}),
            ("set_work_date", {"kind": "start", "value": "2027-01-04"}),
            ("add_work_blocker", {"blocker": "W-1"}),
        ],
    )
    async def test_agent_read_is_refused_every_write_tool(
        self, tool: str, arguments: dict[str, object]
    ) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            _, task = await _project_with_task(client, auth, persons[0]["id"])
            reader = await agent_token(client, auth, persons[0]["id"], write=False)
            ref = await _ref(client, reader, "Level the base")
            result = await call(
                client,
                reader,
                tool,
                item=ref,
                **arguments,
                why="w",
                source="s",
                dry_run=False,
            )
            assert result == {
                "error": f"This token lacks the tracker:write scope for {tool}",
                "code": "FORBIDDEN",
            }
            history = await _history(client, auth, task)
            assert [c for c in history if c["actor_kind"] == "agent"] == []


class TestEndpoint:
    async def test_session_cookie_and_missing_token_get_401(self) -> None:
        async with mcp_app() as client:
            _, auth = await setup_and_login(client)
            response = await client.post("/mcp", json={}, auth=auth)
            assert response.status_code == 401
            assert response.headers["www-authenticate"].startswith("Bearer")

    @pytest.mark.parametrize(
        "header", [None, "Basic abc", "Bearer", "Bearer cfns_nonsense"]
    )
    async def test_missing_and_malformed_bearer_is_refused(
        self, header: str | None
    ) -> None:
        async with mcp_app() as client:
            headers = {} if header is None else {"Authorization": header}
            with capture_logs() as logs:
                response = await client.post("/mcp", json={}, headers=headers)
            assert response.status_code == 401
            assert response.headers["www-authenticate"].startswith("Bearer")
            refused = [e for e in logs if e["event"] == "service_token_refused"]
            assert [e["route"] for e in refused] == ["/mcp"]

    async def test_expired_token_is_refused(self) -> None:
        async with mcp_app() as client:
            persons, _ = await setup_and_login(client)
            client.cookies.clear()
            expired = await create_token_at(
                days_ago(100), role="agent-read", for_person_id=persons[0]["id"]
            )
            response = await client.post("/mcp", json={}, auth=expired)
            assert response.status_code == 401
            assert "expired" in response.text.lower()

    async def test_revoked_token_is_refused(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            record, bearer = await create_token(
                client,
                auth,
                name="gone",
                role="agent-read",
                for_person_id=persons[0]["id"],
            )
            await client.post(f"/api/v1/tokens/{record['id']}/revoke", auth=auth)
            client.cookies.clear()
            response = await client.post("/mcp", json={}, auth=bearer)
            assert response.status_code == 401

    @pytest.mark.parametrize("role", ["importer", "sync"])
    async def test_non_agent_token_is_refused(self, role: str) -> None:
        async with mcp_app() as client:
            _, auth = await setup_and_login(client)
            _, bearer = await create_token(client, auth, name="job", role=role)
            client.cookies.clear()
            assert (await client.post("/mcp", json={}, auth=bearer)).status_code == 401

    async def test_agent_write_broadcasts_work(self, monkeypatch) -> None:
        from src.infrastructure.events import event_bus as bus

        seen: list[str] = []
        monkeypatch.setattr(bus.event_bus, "broadcast", lambda *e: seen.extend(e))
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            seen.clear()
            ref = await _ref(client, writer, "Level the base")
            await call(
                client,
                writer,
                "update_work_item",
                item=ref,
                changes={"status": "on_hold"},
                why="paused",
                source="text 12",
                dry_run=False,
            )
            assert "work" in seen


class TestChangeRecordsAndTiers:
    async def test_agent_change_carries_its_record(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            _, task = await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            ref = await _ref(client, writer, "Level the base")
            out = await call(
                client,
                writer,
                "update_work_item",
                item=ref,
                changes={"status": "done"},
                expect={"status": "open"},
                why="Finished",
                source="photo from the site",
                dry_run=False,
            )
            assert out["fields"][0]["outcome"] == "applied"
            [change] = [
                c
                for c in await _history(client, auth, task)
                if c["field"] == "status" and c["actor_kind"] == "agent"
            ]
            assert change["actor_kind"] == "agent"
            assert change["token_name"] == "checker"
            assert change["for_person_id"] == persons[0]["id"]
            assert change["channel"] == "mcp"
            assert change["source"] == "photo from the site"
            assert change["value_read"] == "open"

    async def test_agent_label_is_stored_shown_and_exported(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            _, task = await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            ref = await _ref(client, writer, "Level the base")
            for status, label in (("on_hold", " morning-check "), ("open", None)):
                out = await call(
                    client,
                    writer,
                    "update_work_item",
                    item=ref,
                    changes={"status": status},
                    why="w",
                    source="s",
                    dry_run=False,
                    **({"agent_label": label} if label else {}),
                )
                assert out["fields"][0]["outcome"] == "applied", out
            labels = [
                (c["new_value"], c["agent_label"])
                for c in await _history(client, auth, task)
                if c["actor_kind"] == "agent"
            ]
            assert sorted(labels) == [("on_hold", "morning-check"), ("open", None)]
            _, sync = await create_token(client, auth, name="sync", role="sync")
            client.cookies.clear()
            export = (await client.get("/api/ext/v1/tracker/export", auth=sync)).json()
            exported = {
                c["new_value"]: (c["token_name"], c["role"], c["agent_label"])
                for c in export["changes"]
                if c["actor_kind"] == "agent"
            }
            assert exported == {
                "on_hold": ("checker", "agent-write", "morning-check"),
                "open": ("checker", "agent-write", None),
            }
            item = await call(client, writer, "get_work_item", item=ref)
            assert "checker (self-declared: morning-check)" in {
                h["by"] for h in item["history"]
            }

    @pytest.mark.parametrize("label", ["a" * 41, "who/what", 7])
    async def test_bad_agent_label_is_refused_and_writes_nothing(
        self, label: object
    ) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            _, task = await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            ref = await _ref(client, writer, "Level the base")
            out = await call(
                client,
                writer,
                "update_work_item",
                item=ref,
                changes={"status": "done"},
                why="w",
                source="photo",
                dry_run=False,
                agent_label=label,
            )
            assert "agent_label" in out["error"]
            history = await _history(client, auth, task)
            assert [c for c in history if c["actor_kind"] == "agent"] == []

    async def test_write_without_source_is_refused(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            ref = await _ref(client, writer, "Level the base")
            out = await call(
                client,
                writer,
                "update_work_item",
                item=ref,
                changes={"status": "done"},
                why="done",
                source="",
                dry_run=False,
            )
            assert "source" in out["error"]

    async def test_dry_run_writes_nothing(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            _, task = await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            ref = await _ref(client, writer, "Level the base")
            before = len(await _history(client, auth, task))
            out = await call(
                client,
                writer,
                "update_work_item",
                item=ref,
                changes={"status": "done"},
                why="done",
                source="photo",
            )
            assert out["fields"][0]["outcome"] == "would apply"
            assert len(await _history(client, auth, task)) == before
            assert (await _item(client, auth, task))["status"] == "open"

    @pytest.mark.parametrize(
        ("changes", "outcome"),
        [
            ({"status": "done"}, "applied"),
            ({"status": "on_hold"}, "applied"),
            ({"lead_time_days": 5}, "applied"),
            ({"title": "Level it"}, "held"),
            ({"target": "2027-03-01"}, "held"),
            ({"area_key": "yard"}, "held"),
            ({"status": "dropped"}, "held"),
            ({"shared_with": "viewers"}, "held"),
        ],
    )
    async def test_tier_of_each_field(self, changes: dict, outcome: str) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            ref = await _ref(client, writer, "Level the base")
            out = await call(
                client,
                writer,
                "update_work_item",
                item=ref,
                changes=changes,
                why="from a message",
                source="mail 7",
                dry_run=False,
            )
            assert out["fields"][0]["outcome"] == outcome

    @pytest.mark.parametrize(
        "changes",
        [{"decided_by": "nobody"}, {"owner_person_id": "<alice>"}],
    )
    async def test_a_change_no_one_could_settle_is_refused_not_held(
        self, changes: dict
    ) -> None:
        """A decider on a task, or an owner on one, breaks a rule however it is
        settled: it is refused at once, not left in the held list."""
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            out = await call(
                client, writer, "update_work_item",
                item=await _ref(client, writer, "Level the base"),
                changes={k: persons[0]["id"] if v == "<alice>" else v
                         for k, v in changes.items()},
                why="w", source="s", dry_run=False,
            )  # fmt: skip
            assert out.get("code") == "VALIDATION_ERROR", out
            assert (await client.get("/api/v1/work/held", auth=auth)).json() == []

    async def test_owner_change_and_notes_are_held(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            project, _ = await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            ref = await _ref(client, writer, "Shed")
            held = await call(
                client,
                writer,
                "update_work_item",
                item=ref,
                changes={"owner_person_id": persons[1]["id"]},
                why="asked",
                source="text",
                dry_run=False,
            )
            assert held["fields"][0]["outcome"] == "held"
            assert (await _item(client, auth, project))["owner_person_id"] == persons[
                0
            ]["id"]
            notes = await call(
                client,
                writer,
                "update_work_item",
                item=ref,
                changes={"notes": "Use the long screws"},
                why="x",
                source="x",
                dry_run=False,
            )
            assert notes["fields"][0]["outcome"] == "held"
            assert not (await _item(client, auth, project))["notes"]
            held_notes = next(
                c
                for c in (await client.get("/api/v1/work/held", auth=auth)).json()
                if c["field"] == "notes"
            )
            settled = await client.post(
                f"/api/v1/work/changes/{held_notes['id']}/settle",
                json={"apply": True},
                auth=auth,
            )
            assert settled.status_code == 200, settled.text
            assert (await _item(client, auth, project))[
                "notes"
            ] == "Use the long screws"

    async def test_agent_cannot_record_a_decider_as_not_recorded(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            parent = await _ref(client, writer, "Shed")
            for tool, arguments in (
                (
                    "add_work_item",
                    {
                        "type": "decision",
                        "title": "Which gate",
                        "parent": parent,
                        "fields": {"decided_by": "not_recorded"},
                    },
                ),
                (
                    "update_work_item",
                    {"item": parent, "changes": {"decided_by": "not_recorded"}},
                ),
            ):
                out = await call(
                    client,
                    writer,
                    tool,
                    **arguments,
                    why="w",
                    source="s",
                    dry_run=False,
                )
                assert "Only the import" in out["error"]

    async def test_new_project_lands_proposed_and_task_applies(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            project = await call(
                client,
                writer,
                "add_work_item",
                type="project",
                title="Gutters",
                why="seen in mail",
                source="mail 3",
                dry_run=False,
            )
            assert project["status"] == "proposed"
            parent = await _ref(client, writer, "Shed")
            task = await call(
                client,
                writer,
                "add_work_item",
                type="task",
                title="Buy gravel",
                parent=parent,
                why="list",
                source="order 5",
                dry_run=False,
            )
            assert task["status"] == "open"

    @pytest.mark.parametrize(
        ("fields", "status"),
        [
            ({"lead_time_days": 3}, "open"),
            ({"target": "2027-01-01"}, "proposed"),
            ({"area_key": "yard", "shared_with": "viewers"}, "proposed"),
            ({"lead_time_days": 3, "target": "2027-01-01"}, "proposed"),
        ],
    )
    async def test_a_held_field_lands_the_new_item_proposed(
        self, fields: dict, status: str
    ) -> None:
        """One rule for a field, whichever tool sets it: what update_work_item holds,
        add_work_item lands Proposed with the item, for its owner's yes."""
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            task = await call(
                client,
                writer,
                "add_work_item",
                type="task",
                title="Buy gravel",
                parent=await _ref(client, writer, "Shed"),
                fields=fields,
                why="list",
                source="order 5",
                dry_run=False,
            )
            assert task["status"] == status, task
            stored = await call(client, writer, "get_work_item", item=task["ref"])
            assert stored["status"] == status

    async def test_an_owner_on_a_new_project_lands_it_proposed(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            out = await call(
                client,
                writer,
                "add_work_item",
                type="project",
                title="Gutters",
                fields={"owner_person_id": persons[1]["id"]},
                why="seen in mail",
                source="mail 3",
                dry_run=False,
            )
            assert out["status"] == "proposed", out

    async def test_proposed_task_stays_out_of_open_counts(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            parent = await _ref(client, writer, "Shed")
            dry = await call(
                client,
                writer,
                "add_work_item",
                type="task",
                title="Maybe paint it",
                parent=parent,
                proposed=True,
                why="a guess from a chat",
                source="text 4",
            )
            assert dry == {
                "dry_run": True,
                "would_create": "task",
                "status": "proposed",
            }
            made = await call(
                client,
                writer,
                "add_work_item",
                type="task",
                title="Maybe paint it",
                parent=parent,
                proposed=True,
                why="a guess from a chat",
                source="text 4",
                agent_label="planner",
                dry_run=False,
            )
            assert made["status"] == "proposed"
            checks = (
                await client.get("/api/ext/v1/tracker/checks", auth=writer)
            ).json()
            assert checks["counts"]["task"] == {"open": 1, "proposed": 1}
            view = (await client.get("/api/v1/work", auth=auth)).json()
            [proposal] = [
                x for x in view["needs_you"] if x["title"] == "Maybe paint it"
            ]
            assert (proposal["badge"], proposal["can_mark_done"]) == ("Proposed", False)
            item = await call(client, writer, "get_work_item", item=made["ref"])
            assert item["status"] == "proposed"
            assert "checker (self-declared: planner)" in {
                h["by"] for h in item["history"]
            }

    async def test_held_change_survives_a_restart_and_settles(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            _, task = await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            ref = await _ref(client, writer, "Level the base")
            await call(
                client,
                writer,
                "update_work_item",
                item=ref,
                changes={"title": "Level the pad"},
                why="renamed in mail",
                source="mail 9",
                dry_run=False,
            )
            # A fresh app is a restart: the held change lives in the change log.
            restarted = AsyncClient(
                transport=ASGITransport(app=create_app()), base_url="http://test"
            )
            held = (await restarted.get("/api/v1/work/held", auth=auth)).json()
            assert [h["new_value"] for h in held] == ["Level the pad"]
            settled = await restarted.post(
                f"/api/v1/work/changes/{held[0]['id']}/settle",
                json={"apply": True},
                auth=auth,
            )
            assert settled.status_code == 200, settled.text
            assert settled.json()["settled_outcome"] == "applied"
            assert settled.json()["settled_by_person_id"] == persons[0]["id"]
            assert (await _item(restarted, auth, task))["title"] == "Level the pad"
            assert (await restarted.get("/api/v1/work/held", auth=auth)).json() == []
            await restarted.aclose()


async def _web_item(
    client: AsyncClient, auth: CookieAuth, type_: str, title: str, parent: str, **body
) -> str:
    response = await client.post(
        "/api/v1/work/items",
        json={"type": type_, "title": title, "parent_id": parent, "why": "w", **body},
        auth=auth,
    )
    assert response.status_code == 201, response.text
    return response.json()


class TestStatusMoves:
    """An agent does what a doer does to open work; the rest is a person's, or Choose's."""

    async def test_an_agent_moves_only_open_work(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            alice = persons[0]["id"]
            project, _ = await _project_with_task(client, auth, alice)
            decision = await _web_item(
                client, auth, "decision", "Pick roof", project,
                fields={"owner_person_id": alice},
            )  # fmt: skip
            metal = await _web_item(client, auth, "option", "Metal", decision)
            await _web_item(client, auth, "option", "Shingle", decision)
            chose = await client.post(
                f"/api/v1/work/decisions/{decision}/choose",
                json={"option_ids": [metal], "why": "w"},
                auth=auth,
            )
            assert chose.status_code == 200, chose.text
            await client.post(
                f"/api/v1/work/decisions/{decision}/confirm", json={"why": "w"},
                auth=await login_as_bob(client),
            )  # fmt: skip
            await _web_item(
                client, auth, "decision", "Pick paint", project,
                fields={"owner_person_id": alice},
            )  # fmt: skip
            await _web_item(
                client, auth, "task", "Maybe paint", project, status="proposed"
            )
            dropped = await _web_item(client, auth, "task", "Old idea", project)
            await client.patch(
                f"/api/v1/work/items/{dropped}",
                json={"changes": {"status": "dropped"}, "why": "no"},
                auth=auth,
            )
            writer = await agent_token(client, auth, alice, write=True)
            client.cookies.clear()
            found = await call(client, writer, "search_work", open_only=False)
            refs = {i["title"]: i["ref"] for i in found["items"]}

            async def move(title: str, status: str) -> dict:
                return await call(
                    client, writer, "update_work_item", item=refs[title],
                    changes={"status": status}, why="mail says so", source="mail 1",
                    dry_run=False,
                )  # fmt: skip

            for title, status in (
                ("Pick roof", "open"),
                ("Old idea", "open"),
                ("Maybe paint", "open"),
                ("Pick paint", "done"),
            ):
                refused = await move(title, status)
                assert "error" in refused, (title, refused)
            assert (await move("Level the base", "on_hold"))["fields"][0][
                "outcome"
            ] == "applied"
            assert (await move("Level the base", "dropped"))["fields"][0][
                "outcome"
            ] == "held"
            tracker = (await client.get("/api/v1/work/tracker", auth=auth)).json()
            assert {i["title"]: i["status"] for i in tracker["items"]} == {
                "Shed": "open",
                "Level the base": "on_hold",
                "Pick roof": "final",
                "Metal": "decided",
                "Shingle": "dropped",
                "Pick paint": "open",
                "Maybe paint": "proposed",
                "Old idea": "dropped",
            }

    async def test_a_person_reopens_a_decision_only_with_reopen(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            project, _ = await _project_with_task(client, auth, persons[0]["id"])
            decision = await _web_item(
                client, auth, "decision", "Pick roof", project,
                fields={"owner_person_id": persons[0]["id"]},
            )  # fmt: skip
            metal = await _web_item(client, auth, "option", "Metal", decision)
            await client.post(
                f"/api/v1/work/decisions/{decision}/choose",
                json={"option_ids": [metal], "why": "w"},
                auth=auth,
            )
            patched = await client.patch(
                f"/api/v1/work/items/{decision}",
                json={"changes": {"status": "open"}, "why": "rethink"},
                auth=auth,
            )
            assert patched.status_code == 422
            assert "Reopen" in patched.text

    @pytest.mark.parametrize("status", ["decided", "final", "done", "dropped"])
    async def test_a_new_decision_starts_undecided(self, status: str) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            project, _ = await _project_with_task(client, auth, persons[0]["id"])
            response = await client.post(
                "/api/v1/work/items",
                json={
                    "type": "decision",
                    "title": "Final at birth",
                    "parent_id": project,
                    "status": status,
                    "why": "w",
                    "fields": {"owner_person_id": persons[0]["id"]},
                },
                auth=auth,
            )
            assert response.status_code == 422, response.text

    async def test_a_tick_does_not_close_a_decision(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            alice = persons[0]["id"]
            project, _ = await _project_with_task(client, auth, alice)
            decision = await _web_item(
                client, auth, "decision", "Pick", project,
                fields={"owner_person_id": alice},
            )  # fmt: skip
            _, sync = await create_token(client, auth, name="sync", role="sync")
            writer = await agent_token(client, auth, alice, write=True)
            client.cookies.clear()
            ref = await _ref(client, writer, "Pick")
            ticked = await client.post(
                f"/api/ext/v1/tracker/items/{ref}/done",
                json={"person_id": alice, "event_id": "d1", "at": NOW},
                auth=sync,
            )
            assert ticked.status_code == 422, ticked.text
            assert (await _item(client, auth, decision))["status"] == "open"


class TestArguments:
    """Every call is checked against its tool's schema before anything runs, and
    refused as the ext routes refuse a body: VALIDATION_ERROR, each field by path."""

    @pytest.mark.parametrize(
        ("tool", "arguments", "path"),
        [
            ("update_work_item", {"changes": {"asked_on": 5}}, "changes.asked_on"),
            (
                "update_work_item",
                {"changes": {"lead_time_days": "three"}},
                "changes.lead_time_days",
            ),
            ("update_work_item", {"changes": {"status": 7}}, "changes.status"),
            (
                "update_work_item",
                {"changes": {"shared_with": "everyone"}},
                "changes.shared_with",
            ),
            (
                "update_work_item",
                {"changes": {"miss_cost": ["a"]}},
                "changes.miss_cost",
            ),
            (
                "update_work_item",
                {"changes": {"parent_id": "W-1"}},
                "changes.parent_id",
            ),
            ("update_work_item", {"changes": {}}, "changes names at least one field"),
            ("update_work_item", {"changes": {"title": "x"}, "foo": 1}, "foo"),
            ("add_work_item", {"type": "task"}, "title"),
            ("set_work_date", {"kind": "start", "value": "next week"}, "value"),
            ("add_work_blocker", {"blocker": "W-1"}, "item"),
            ("file_capture", {"capture": "not an id"}, "capture"),
        ],
    )
    async def test_a_bad_argument_is_refused_by_its_path(
        self, tool: str, arguments: dict, path: str
    ) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            item = (
                {}
                if "blocker" in arguments or tool == "file_capture"
                else {"item": await _ref(client, writer, "Level the base")}
            )
            out = await call(
                client, writer, tool, why="w", source="s", dry_run=False,
                **({} if tool == "add_work_item" else item), **arguments,
            )  # fmt: skip
            assert out.get("code") == "VALIDATION_ERROR", out
            assert path in out["error"]


class TestDryRuns:
    """A dry run is the write rolled back: it refuses what the write refuses."""

    async def _same_refusal(
        self, client: AsyncClient, writer: Bearer, tool: str, **arguments: object
    ) -> str:
        said = {"why": "w", **({} if tool == "file_capture" else {"source": "s"})}
        dry = await call(client, writer, tool, **said, **arguments)
        real = await call(client, writer, tool, **said, dry_run=False, **arguments)
        assert "error" in dry, dry
        assert dry == real
        return dry["error"]

    async def test_each_tool_refuses_on_a_dry_run_what_it_refuses(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            alice = persons[0]["id"]
            await _project_with_task(client, auth, alice)
            writer = await agent_token(client, auth, alice, write=True)
            shed = await _ref(client, writer, "Shed")
            task = await _ref(client, writer, "Level the base")
            twice = await self._same_refusal(
                client, writer, "add_work_item", type="task", title="Gate",
                parent=shed, fields={"title": "Gate"},
            )  # fmt: skip
            assert "once" in twice
            assert "parent" in await self._same_refusal(
                client, writer, "add_work_item", type="task", title="Gate"
            )
            assert "loop" in await self._same_refusal(
                client, writer, "add_work_blocker", item=shed, blocker=task
            )
            assert "label" in await self._same_refusal(
                client, writer, "add_work_blocker", item=task, blocker=shed,
                agent_label="<script>",
            )  # fmt: skip
            assert "under this one are still open" in await self._same_refusal(
                client, writer, "update_work_item", item=shed,
                changes={"status": "done"},
            )  # fmt: skip
            assert "kind" in await self._same_refusal(
                client, writer, "set_work_date", item=task, kind="someday",
                value="2027-01-01",
            )  # fmt: skip
            captured = await client.post(
                "/api/ext/v1/tracker/captures",
                json={"person_id": alice, "event_id": "c1", "text": "Gate", "at": NOW},
                auth=(await create_token(client, auth, name="s", role="sync"))[1],
            )
            assert captured.status_code == 200, captured.text
            assert "decision" in await self._same_refusal(
                client, writer, "file_capture", capture=captured.json()["id"],
                type="option", title="Gate", parent=task,
            )  # fmt: skip

    async def test_a_dry_run_keeps_nothing(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            _, task = await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            shed = await _ref(client, writer, "Shed")
            before = await client.get("/api/v1/work/tracker", auth=auth)
            history = await _history(client, auth, task)
            dry = await call(
                client, writer, "add_work_item", type="project", title="Gutters",
                fields={"target": "2027-01-01"}, why="w", source="s",
            )  # fmt: skip
            assert dry == {
                "dry_run": True,
                "would_create": "project",
                "status": "proposed",
            }
            for tool, arguments in (
                ("update_work_item", {"item": shed, "changes": {"title": "Barn"}}),
                (
                    "set_work_date",
                    {"item": shed, "kind": "start", "value": "2027-01-01"},
                ),
            ):
                out = await call(client, writer, tool, why="w", source="s", **arguments)
                assert out["dry_run"] is True, out
            after = await client.get("/api/v1/work/tracker", auth=auth)
            assert after.json()["items"] == before.json()["items"]
            assert await _history(client, auth, task) == history
            assert (await client.get("/api/v1/work/held", auth=auth)).json() == []


class TestStaleWrites:
    async def test_agent_stale_write_is_held_while_a_persons_applies(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            _, task = await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            ref = await _ref(client, writer, "Level the base")
            # Bob changes the status after the agent read it.
            await client.patch(
                f"/api/v1/work/items/{task}",
                json={"changes": {"status": "on_hold"}, "why": "rain"},
                auth=auth,
            )
            stale = await call(
                client,
                writer,
                "update_work_item",
                item=ref,
                changes={"status": "done"},
                expect={"status": "open"},
                why="done",
                source="photo",
                dry_run=False,
            )
            assert stale["fields"][0]["outcome"] == "held"
            assert "stale" in stale["fields"][0]["reason"]
            assert (await _item(client, auth, task))["status"] == "on_hold"
            # A person's write from an old read applies and keeps the value it replaced.
            person = await client.patch(
                f"/api/v1/work/items/{task}",
                json={
                    "changes": {"status": "open"},
                    "expect": {"status": "open"},
                    "why": "dry",
                },
                auth=auth,
            )
            assert person.status_code == 200
            change = next(
                c
                for c in await _history(client, auth, task)
                if c["field"] == "status" and c["new_value"] == "open"
            )
            assert (change["old_value"], change["value_read"]) == ("on_hold", "open")

    async def test_stale_date_is_held(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            _, task = await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            ref = await _ref(client, writer, "Level the base")
            out = await call(
                client,
                writer,
                "set_work_date",
                item=ref,
                kind="booked",
                value="2027-02-01",
                expect="2027-01-01",
                why="moved",
                source="mail",
                dry_run=False,
            )
            assert out["outcome"] == "held"
            fresh = await call(
                client,
                writer,
                "set_work_date",
                item=ref,
                kind="booked",
                value="2027-02-01",
                why="booked",
                source="mail 4",
                dry_run=False,
            )
            assert fresh["outcome"] == "applied"
            dates = (await _item(client, auth, task))["dates"]
            assert dates == [
                {
                    "kind": "booked",
                    "value": "2027-02-01",
                    "source": "mail 4",
                    "confirmed_on": dates[0]["confirmed_on"],
                }
            ]


class TestUndo:
    async def test_undo_restores_then_shows_both_after_an_edit(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            _, task = await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            ref = await _ref(client, writer, "Level the base")
            await call(
                client,
                writer,
                "update_work_item",
                item=ref,
                changes={"status": "on_hold"},
                why="paused",
                source="text",
                dry_run=False,
            )
            [agent_change] = (
                await client.get("/api/v1/work/agent-changes", auth=auth)
            ).json()
            undone = await client.post(
                f"/api/v1/work/changes/{agent_change['id']}/undo", auth=auth
            )
            assert undone.json()["undone"] is True
            assert (await _item(client, auth, task))["status"] == "open"
            await call(
                client,
                writer,
                "update_work_item",
                item=ref,
                changes={"lead_time_days": 3},
                why="supplier",
                source="quote",
                dry_run=False,
            )
            [later] = (await client.get("/api/v1/work/agent-changes", auth=auth)).json()
            assert later["moved"] == []
            await client.patch(
                f"/api/v1/work/items/{task}",
                json={"changes": {"lead_time_days": 9}, "why": "phoned"},
                auth=auth,
            )
            [moved] = (await client.get("/api/v1/work/agent-changes", auth=auth)).json()
            assert moved["moved"] == [
                {"field": "lead_time_days", "agent_value": "3", "current_value": "9"}
            ]
            kept = await client.post(
                f"/api/v1/work/changes/{later['id']}/undo", auth=auth
            )
            assert kept.json() == {"undone": False}
            assert (await _item(client, auth, task))["lead_time_days"] == 9

    @pytest.mark.parametrize(
        "changes",
        [
            {"waiting_on_party_id": "<party>", "asked_on": "2026-12-01"},
            {
                "firm_due": "2027-02-01",
                "firm_due_set_by_party_id": "<party>",
                "miss_cost": "a late fee",
            },
        ],
    )
    async def test_undo_takes_back_fields_set_together(self, changes: dict) -> None:
        """A wait and its date asked, or a firm due with its setter and miss cost, set
        in one write, are one change to review and to undo."""
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            _, task = await _project_with_task(client, auth, persons[0]["id"])
            party = await client.post(
                "/api/v1/work/parties",
                json={"name": "Roofer", "kind": "firm", "why": "w"},
                auth=auth,
            )
            changes = {
                k: party.json()["id"] if v == "<party>" else v
                for k, v in changes.items()
            }
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            await call(
                client, writer, "update_work_item",
                item=await _ref(client, writer, "Level the base"), changes=changes,
                why="asked", source="mail", dry_run=False,
            )  # fmt: skip
            [write] = (await client.get("/api/v1/work/agent-changes", auth=auth)).json()
            assert {c["field"] for c in write["changes"]} == set(changes)
            undone = await client.post(
                f"/api/v1/work/changes/{write['id']}/undo", auth=auth
            )
            assert undone.status_code == 200, undone.text
            assert undone.json()["undone"] is True
            item = await _item(client, auth, task)
            assert {k: item[k] for k in changes} == dict.fromkeys(changes)
            assert (
                await client.get("/api/v1/work/agent-changes", auth=auth)
            ).json() == []
            again = await client.post(
                f"/api/v1/work/changes/{write['changes'][-1]['id']}/undo", auth=auth
            )
            assert again.status_code == 422

    async def test_only_the_items_owner_undoes_an_agent_change(self) -> None:
        async with mcp_app() as client:
            persons, alice = await setup_and_login(client)
            bob = await login_as_bob(client)
            await _project_with_task(client, alice, persons[0]["id"])
            writer = await agent_token(client, alice, persons[0]["id"], write=True)
            await call(
                client, writer, "update_work_item",
                item=await _ref(client, writer, "Level the base"),
                changes={"lead_time_days": 4}, why="w", source="s", dry_run=False,
            )  # fmt: skip
            [change] = (
                await client.get("/api/v1/work/agent-changes", auth=alice)
            ).json()
            assert (
                await client.get("/api/v1/work/agent-changes", auth=bob)
            ).json() == []
            refused = await client.post(
                f"/api/v1/work/changes/{change['id']}/undo", auth=bob
            )
            assert refused.status_code == 403

    async def test_a_made_item_is_one_change_and_undo_drops_it(self) -> None:
        """An item an agent made is one change on the review page and in the first
        view's count, with the fields it was made with; Undo drops it, as No does,
        and its history keeps every field's change."""
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            out = await call(
                client, writer, "add_work_item", type="task", title="Haul debris",
                parent=await _ref(client, writer, "Shed"),
                fields={"lead_time_days": 3}, why="list", source="mail", dry_run=False,
            )  # fmt: skip
            assert out["status"] == "open"
            [made] = (await client.get("/api/v1/work/agent-changes", auth=auth)).json()
            assert (made["made"], made["moved"]) == (True, [])
            assert {
                "ref",
                "title",
                "type",
                "parent_id",
                "status",
                "lead_time_days",
            } <= {c["field"] for c in made["changes"]}
            assert (await client.get("/api/v1/work", auth=auth)).json()[
                "agent_changes"
            ] == 1
            undone = await client.post(
                f"/api/v1/work/changes/{made['id']}/undo", auth=auth
            )
            assert undone.json() == {"undone": True}
            tracker = (await client.get("/api/v1/work/tracker", auth=auth)).json()
            item = next(i for i in tracker["items"] if i["title"] == "Haul debris")
            assert (item["status"], item["lead_time_days"]) == ("dropped", 3)
            assert (
                await client.get("/api/v1/work/agent-changes", auth=auth)
            ).json() == []
            history = await _history(client, auth, item["id"])
            assert {c["state"] for c in history if c["actor_kind"] == "agent"} == {
                "undone"
            }
            [drop] = [c for c in history if c["actor_kind"] == "person"]
            assert (drop["field"], drop["new_value"]) == ("status", "dropped")
            from src.application.runner import execute_use_case
            from src.application.use_cases.work.held import undo_counts

            assert await execute_use_case(undo_counts) == {"checker": 1}

    async def test_a_made_item_changed_since_is_not_undone(self) -> None:
        """After its owner moves an item an agent made, the write shows what moved,
        with no Undo, and an undo writes nothing."""
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            await call(
                client, writer, "add_work_item", type="task", title="Haul debris",
                parent=await _ref(client, writer, "Shed"),
                why="list", source="mail", dry_run=False,
            )  # fmt: skip
            [made] = (await client.get("/api/v1/work/agent-changes", auth=auth)).json()
            item = made["changes"][0]["record_id"]
            done = await client.patch(
                f"/api/v1/work/items/{item}",
                json={"changes": {"status": "done"}, "why": "Hauled"},
                auth=auth,
            )
            assert done.status_code == 200, done.text
            [moved] = (await client.get("/api/v1/work/agent-changes", auth=auth)).json()
            assert moved["moved"] == [
                {"field": "status", "agent_value": "open", "current_value": "done"}
            ]
            kept = await client.post(
                f"/api/v1/work/changes/{made['id']}/undo", auth=auth
            )
            assert kept.json() == {"undone": False}
            assert (await _item(client, auth, item))["status"] == "done"

    async def test_an_agents_proposal_is_a_proposal_not_an_agent_change(
        self,
    ) -> None:
        """An item an agent made as Proposed waits under the reader's proposals only:
        the review list and the first view's count leave it out, before and after
        its owner says yes."""
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            out = await call(
                client, writer, "add_work_item", type="task", title="Haul debris",
                parent=await _ref(client, writer, "Shed"), proposed=True,
                why="list", source="mail", dry_run=False,
            )  # fmt: skip
            assert out["status"] == "proposed"
            view = (await client.get("/api/v1/work", auth=auth)).json()
            [line] = [
                line for line in view["needs_you"] if line["title"] == "Haul debris"
            ]
            assert line["can_answer"] is True
            assert view["agent_changes"] == 0
            assert (
                await client.get("/api/v1/work/agent-changes", auth=auth)
            ).json() == []
            yes = await client.patch(
                f"/api/v1/work/items/{line['id']}",
                json={"changes": {"status": "open"}, "why": "Yes"},
                auth=auth,
            )
            assert yes.status_code == 200, yes.text
            assert (
                await client.get("/api/v1/work/agent-changes", auth=auth)
            ).json() == []
            assert (await client.get("/api/v1/work", auth=auth)).json()[
                "agent_changes"
            ] == 0

    async def test_an_agents_new_item_from_a_capture_undoes_as_one(self) -> None:
        """An item an agent filed from a capture is a proposal, not an agent change;
        undoing its write drops the item and puts the capture back on its person's
        Captured list."""
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            alice = persons[0]["id"]
            await _project_with_task(client, auth, alice)
            capture = await _capture(client, auth, alice, "Paint the shed")
            writer = await agent_token(client, auth, alice, write=True)
            await call(
                client, writer, "file_capture", capture=capture, type="task",
                title="Paint the shed", parent=await _ref(client, writer, "Shed"),
                why="From the notice", dry_run=False,
            )  # fmt: skip
            assert (
                await client.get("/api/v1/work/agent-changes", auth=auth)
            ).json() == []
            tracker = (await client.get("/api/v1/work/tracker", auth=auth)).json()
            item = next(i for i in tracker["items"] if i["title"] == "Paint the shed")
            assert item["status"] == "proposed"
            filing = next(
                c
                for c in await _history(client, auth, item["id"])
                if c["field"] == "capture"
            )
            undone = await client.post(
                f"/api/v1/work/changes/{filing['id']}/undo", auth=auth
            )
            assert undone.json() == {"undone": True}
            assert await _filed_as(client, auth, capture) is None
            assert (await _item(client, auth, item["id"]))["status"] == "dropped"

    async def test_no_to_a_filed_proposal_puts_the_capture_back(self) -> None:
        """A No to an item an agent filed from Alice's capture drops the item and
        reopens the capture in the one write, whichever person answers it."""
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            alice = persons[0]["id"]
            await _project_with_task(client, auth, alice)
            capture = await _capture(client, auth, alice, "Paint the shed")
            item = await _file_as_agent(client, auth, alice, capture)
            no = {"changes": {"status": "dropped"}, "why": "No"}
            answered = await client.patch(
                f"/api/v1/work/items/{item}", json=no, auth=await login_as_bob(client)
            )
            assert answered.status_code == 200, answered.text
            assert (await _item(client, auth, item))["status"] == "dropped"
            assert await _filed_as(client, auth, capture) is None
            view = (await client.get("/api/v1/work", auth=auth)).json()
            assert [c["text"] for c in view["captures"]] == ["Paint the shed"]
            history = await _history(client, auth, item)
            assert {
                (c["field"], c["new_value"])
                for c in history
                if c["actor_kind"] == "person"
            } == {("status", "dropped"), ("capture", None)}
            assert {
                c["id"]
                for c in await _history(client, auth, capture)
                if c["field"] == "filed_as" and c["new_value"] is None
            }

    async def test_yes_to_a_filed_proposal_leaves_the_capture_filed(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            alice = persons[0]["id"]
            await _project_with_task(client, auth, alice)
            capture = await _capture(client, auth, alice, "Paint the shed")
            item = await _file_as_agent(client, auth, alice, capture)
            yes = await client.patch(
                f"/api/v1/work/items/{item}",
                json={"changes": {"status": "open"}, "why": "Yes"},
                auth=auth,
            )
            assert yes.status_code == 200, yes.text
            assert await _filed_as(client, auth, capture) is not None
            view = (await client.get("/api/v1/work", auth=auth)).json()
            assert view["captures"] == []

    async def test_one_write_to_two_fields_is_one_change(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            _, task = await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            await call(
                client, writer, "update_work_item",
                item=await _ref(client, writer, "Level the base"),
                changes={"lead_time_days": 4, "status": "on_hold"},
                why="w", source="s", dry_run=False,
            )  # fmt: skip
            [write] = (await client.get("/api/v1/work/agent-changes", auth=auth)).json()
            assert write["made"] is False
            assert {c["field"] for c in write["changes"]} == {
                "lead_time_days",
                "status",
            }
            undone = await client.post(
                f"/api/v1/work/changes/{write['id']}/undo", auth=auth
            )
            assert undone.json() == {"undone": True}
            item = await _item(client, auth, task)
            assert (item["status"], item["lead_time_days"]) == ("open", None)


async def _capture(
    client: AsyncClient, auth: CookieAuth, person: str, text: str
) -> str:
    """A capture from the daily notice, sent by the sync job as ``person``."""
    _, sync = await create_token(client, auth, name=f"sync-{uuid4().hex}", role="sync")
    response = await client.post(
        "/api/ext/v1/tracker/captures",
        json={"person_id": person, "event_id": str(uuid4()), "text": text, "at": NOW},
        auth=sync,
    )
    assert response.status_code == 200, response.text
    return response.json()["id"]


async def _file_as_agent(
    client: AsyncClient, auth: CookieAuth, person: str, capture: str
) -> str:
    """An agent files the capture as a new task, which lands Proposed; its id."""
    writer = await agent_token(client, auth, person, write=True)
    await call(
        client, writer, "file_capture", capture=capture, type="task",
        title="Paint the shed", parent=await _ref(client, writer, "Shed"),
        why="From the notice", dry_run=False,
    )  # fmt: skip
    item = next(
        i
        for i in (await client.get("/api/v1/work/tracker", auth=auth)).json()["items"]
        if i["title"] == "Paint the shed"
    )
    assert item["status"] == "proposed"
    return item["id"]


async def _filed_as(client: AsyncClient, auth: CookieAuth, capture: str) -> str | None:
    _, sync = await create_token(client, auth, name=f"read-{uuid4().hex}", role="sync")
    export = (await client.get("/api/ext/v1/tracker/export", auth=sync)).json()
    return next(c["filed_as"] for c in export["captures"] if c["id"] == capture)


class TestCaptures:
    async def test_reads_only_the_persons_open_captures(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            alice, bob = persons[0]["id"], persons[1]["id"]
            own = await _capture(client, auth, alice, "Ask about gates")
            await _capture(client, auth, bob, "Bob's thought")
            reader = await agent_token(client, auth, alice, write=False)
            listed = await call(client, reader, "list_captures")
            assert [(c["id"], c["text"]) for c in listed["captures"]] == [
                (own, "Ask about gates")
            ]
            refused = await call(
                client, reader, "file_capture", capture=own, item="W-1", why="w"
            )
            assert refused == {
                "error": "This token lacks the tracker:write scope for file_capture",
                "code": "FORBIDDEN",
            }

    async def test_files_into_a_new_item_proposed_out_of_counts(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            alice = persons[0]["id"]
            await _project_with_task(client, auth, alice)
            capture = await _capture(client, auth, alice, "Paint the shed")
            writer = await agent_token(client, auth, alice, write=True)
            parent = await _ref(client, writer, "Shed")
            args = {
                "capture": capture,
                "type": "task",
                "title": "Paint the shed",
                "parent": parent,
                "why": "From Alice's notice",
                "agent_label": "sorter",
            }
            dry = await call(client, writer, "file_capture", **args)
            assert dry == {
                "dry_run": True,
                "capture": capture,
                "ref": None,
                "new": True,
                "status": "proposed",
            }
            assert len((await call(client, writer, "list_captures"))["captures"]) == 1
            out = await call(client, writer, "file_capture", **args, dry_run=False)
            assert (out["new"], out["status"]) == (True, "proposed")
            assert await call(client, writer, "list_captures") == {"captures": []}
            assert await _filed_as(client, auth, capture) == out["ref"]
            checks = (
                await client.get("/api/ext/v1/tracker/checks", auth=writer)
            ).json()
            assert checks["counts"]["task"] == {"open": 1, "proposed": 1}
            item = await call(client, writer, "get_work_item", item=out["ref"])
            assert item["status"] == "proposed"
            captured = next(h for h in item["history"] if h["field"] == "capture")
            assert captured["new"] == "Paint the shed"
            assert captured["by"] == "checker (self-declared: sorter)"

    async def test_files_onto_an_existing_item(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            alice = persons[0]["id"]
            _, task = await _project_with_task(client, auth, alice)
            capture = await _capture(client, auth, alice, "Base needs more gravel")
            writer = await agent_token(client, auth, alice, write=True)
            ref = await _ref(client, writer, "Level the base")
            out = await call(
                client,
                writer,
                "file_capture",
                capture=capture,
                item=ref,
                why="It is about the base",
                dry_run=False,
            )
            assert out == {
                "dry_run": False,
                "capture": capture,
                "ref": ref,
                "new": False,
                "status": "open",
            }
            [change] = [
                c for c in await _history(client, auth, task) if c["field"] == "capture"
            ]
            assert (change["actor_kind"], change["token_name"], change["role"]) == (
                "agent",
                "checker",
                "agent-write",
            )
            assert change["new_value"] == "Base needs more gravel"
            assert change["source"].startswith("Captured on the daily notice")
            assert (await _item(client, auth, task))["status"] == "open"
            again = await call(
                client,
                writer,
                "file_capture",
                capture=capture,
                item=ref,
                why="again",
                dry_run=False,
            )
            assert again == {
                "error": "This capture was already filed or dismissed",
                "code": "VALIDATION_ERROR",
            }
            [filing] = (
                await client.get("/api/v1/work/agent-changes", auth=auth)
            ).json()
            assert [c["field"] for c in filing["changes"]] == ["capture"]
            undone = await client.post(
                f"/api/v1/work/changes/{filing['id']}/undo", auth=auth
            )
            assert undone.json()["undone"] is True
            assert await _filed_as(client, auth, capture) is None
            view = (await client.get("/api/v1/work", auth=auth)).json()
            assert [c["text"] for c in view["captures"]] == ["Base needs more gravel"]

    async def test_another_persons_capture_is_refused(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            alice, bob = persons[0]["id"], persons[1]["id"]
            _, task = await _project_with_task(client, auth, alice)
            capture = await _capture(client, auth, bob, "Bob's idea")
            writer = await agent_token(client, auth, alice, write=True)
            ref = await _ref(client, writer, "Level the base")
            out = await call(
                client,
                writer,
                "file_capture",
                capture=capture,
                item=ref,
                why="w",
                dry_run=False,
            )
            assert "another person's" in out["error"]
            assert await _filed_as(client, auth, capture) is None
            history = await _history(client, auth, task)
            assert [c for c in history if c["actor_kind"] == "agent"] == []

    @pytest.mark.parametrize(
        "arguments",
        [{}, {"item": "W-2", "type": "task", "title": "Both"}],
        ids=["neither", "both"],
    )
    async def test_needs_one_place_to_file(self, arguments: dict) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            capture = await _capture(client, auth, persons[0]["id"], "Idea")
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            out = await call(
                client, writer, "file_capture", capture=capture, why="w", **arguments
            )
            assert "not both" in out["error"]


class TestHeldOnTheOtherOwnersItem:
    """Alice's agent changes a task under Bob's project: Alice settles what is held,
    Bob sees it on his page and undoes what applied."""

    async def test_bobs_page_shows_the_held_change_and_who_settles_it(self) -> None:
        async with mcp_app() as client:
            persons, alice = await setup_and_login(client)
            alice_id, bob_id = persons[0]["id"], persons[1]["id"]
            bob = await login_as_bob(client)
            project, task = await _project_with_task(client, alice, bob_id)
            writer = await agent_token(client, alice, alice_id, write=True)
            ref = await _ref(client, writer, "Level the base")
            await client.patch(
                f"/api/v1/work/items/{task}",
                json={"changes": {"status": "on_hold"}, "why": "rain"},
                auth=bob,
            )
            await call(
                client, writer, "update_work_item", item=ref,
                changes={"status": "done"}, expect={"status": "open"},
                why="photo of the base", source="photo", dry_run=False,
            )  # fmt: skip
            [held] = (await _item(client, bob, task))["held"]
            assert (held["for_person_id"], held["state"]) == (alice_id, "held")
            assert (held["value_read"], held["current_value"], held["new_value"]) == (
                "open",
                "on_hold",
                "done",
            )
            page = await client.get(f"/api/v1/work/projects/{project}", auth=bob)
            assert [x["title"] for x in page.json()["waiting"]] == ["Level the base"]
            assert (await client.get("/api/v1/work/held", auth=bob)).json() == []
            refused = await client.post(
                f"/api/v1/work/changes/{held['id']}/settle",
                json={"apply": True},
                auth=bob,
            )
            assert refused.status_code == 403

    async def test_a_settlement_shows_in_the_items_record(self) -> None:
        async with mcp_app() as client:
            persons, alice = await setup_and_login(client)
            alice_id = persons[0]["id"]
            bob = await login_as_bob(client)
            _, task = await _project_with_task(client, alice, persons[1]["id"])
            writer = await agent_token(client, alice, alice_id, write=True)
            ref = await _ref(client, writer, "Level the base")
            for title in ("Level the pad", "Level the slab"):
                await call(
                    client, writer, "update_work_item", item=ref,
                    changes={"title": title}, expect={"title": "Level the base"},
                    why="renamed in mail", source="mail", dry_run=False,
                )  # fmt: skip
            pad, slab = sorted(
                (await _item(client, bob, task))["held"], key=itemgetter("new_value")
            )
            for change, apply in ((pad, True), (slab, False)):
                settled = await client.post(
                    f"/api/v1/work/changes/{change['id']}/settle",
                    json={"apply": apply},
                    auth=alice,
                )
                assert settled.status_code == 200, settled.text
            item = await _item(client, bob, task)
            assert (item["title"], item["held"]) == ("Level the pad", [])
            history = await _history(client, bob, task)
            by_id = {c["id"]: c for c in history}
            assert [
                (
                    by_id[c["id"]]["settled_by_person_id"],
                    by_id[c["id"]]["settled_outcome"],
                )
                for c in (pad, slab)
            ] == [(alice_id, "applied"), (alice_id, "refused")]
            applied = next(
                c
                for c in history
                if c["field"] == "title" and c["state"] == "applied"
                and c["new_value"] == "Level the pad"
            )  # fmt: skip
            assert (applied["person_id"], applied["why"]) == (
                alice_id,
                "Applied a held change",
            )

    async def test_bob_undoes_an_agent_change_on_his_item(self) -> None:
        async with mcp_app() as client:
            persons, alice = await setup_and_login(client)
            alice_id, bob_id = persons[0]["id"], persons[1]["id"]
            bob = await login_as_bob(client)
            _, task = await _project_with_task(client, alice, bob_id)
            writer = await agent_token(client, alice, alice_id, write=True)
            await call(
                client, writer, "update_work_item",
                item=await _ref(client, writer, "Level the base"),
                changes={"status": "on_hold"}, why="rain", source="text",
                dry_run=False,
            )  # fmt: skip
            assert (
                await client.get("/api/v1/work/agent-changes", auth=alice)
            ).json() == []
            [change] = (await client.get("/api/v1/work/agent-changes", auth=bob)).json()
            undone = await client.post(
                f"/api/v1/work/changes/{change['id']}/undo", auth=bob
            )
            assert undone.json()["undone"] is True
            assert (await _item(client, bob, task))["status"] == "open"


class TestAnswers:
    async def test_yes_makes_an_unowned_proposal_the_answerers_and_no_drops_it(
        self,
    ) -> None:
        async with mcp_app() as client:
            persons, alice = await setup_and_login(client)
            alice_id, bob_id = persons[0]["id"], persons[1]["id"]
            bob = await login_as_bob(client)
            await _project_with_task(client, alice, alice_id)
            writer = await agent_token(client, alice, alice_id, write=True)
            made = {}
            for title in ("Gutters", "Skylight"):
                made[title] = await call(
                    client, writer, "add_work_item", type="project", title=title,
                    why="seen in mail", source="mail 3", dry_run=False,
                )  # fmt: skip
            tracker = (await client.get("/api/v1/work/tracker", auth=bob)).json()
            ids = {i["title"]: i["id"] for i in tracker["items"]}
            view = (await client.get("/api/v1/work", auth=bob)).json()
            assert {
                x["title"]: x["can_answer"]
                for x in view["needs_you"]
                if x["title"] in ids
            } == {"Gutters": True, "Skylight": True}
            for title, status in (("Gutters", "open"), ("Skylight", "dropped")):
                said = await client.patch(
                    f"/api/v1/work/items/{ids[title]}",
                    json={
                        "changes": {"status": status},
                        "expect": {"status": "proposed"},
                        "why": "Said yes" if status == "open" else "Said no",
                    },
                    auth=bob,
                )
                assert said.status_code == 200, said.text
            gutters = await _item(client, bob, ids["Gutters"])
            assert (gutters["status"], gutters["owner_person_id"]) == ("open", bob_id)
            skylight = await _item(client, bob, ids["Skylight"])
            assert (skylight["status"], skylight["owner_person_id"]) == (
                "dropped",
                None,
            )

    async def test_a_project_page_of_no_project_is_not_found(self) -> None:
        async with app_client() as client:
            persons, alice = await setup_and_login(client)
            _, task = await _project_with_task(client, alice, persons[0]["id"])
            missing = await client.get(f"/api/v1/work/projects/{task}", auth=alice)
            assert missing.status_code == 404
