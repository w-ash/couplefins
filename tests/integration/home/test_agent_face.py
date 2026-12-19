"""v1.17.3: the remote MCP endpoint, agent roles, tiers, held changes, stale writes, undo."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
import json
from uuid import UUID, uuid4

from httpx import AsyncClient
import pytest
from structlog.testing import capture_logs

from src.application.runner import execute_use_case
from src.application.use_cases._shared.home_writes import (
    Actor,
    CreateItemCommand,
    WriteContext,
)
from src.application.use_cases.home.items import create_item
from src.application.use_cases.service_tokens import ServicePrincipal
from src.domain.entities.home import ItemType
from src.interface.mcp.remote import RemoteMcpApp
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
    shared_app,
)
from tests.integration.home._home import read_history

MODERN = "2026-07-28"
NOW = datetime.now(UTC).isoformat()


@asynccontextmanager
async def mcp_app() -> AsyncGenerator[AsyncClient]:
    """A client for the app with the MCP endpoint's lifespan running.

    A context manager, not a fixture: the endpoint's task group must be entered and
    left in the same task.
    """
    app = shared_app()
    # A session manager runs once, so each test gets a new one.
    app.state.remote_mcp.manager = RemoteMcpApp().manager
    async with app_client(app=app) as ac, app.state.remote_mcp.lifespan():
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
            "search_items",
            "get_item",
            "list_captures",
            "list_phases",
        }
        all_tools = {
            t["name"]
            for t in (await rpc(mcp_client, writer, "tools/list"))["result"]["tools"]
        }
        assert {
            "update_item",
            "add_item",
            "set_item_date",
            "add_blocker",
            "file_capture",
        } <= all_tools


async def _project_with_task(
    client: AsyncClient, auth: CookieAuth, owner: str
) -> tuple[str, str]:
    project = await client.post(
        "/api/v1/home/items",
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
        "/api/v1/home/items",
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
    found = await call(client, auth, "search_items", query=title)
    return next(i["ref"] for i in found["items"] if i["title"] == title)


async def _item(client: AsyncClient, auth: CookieAuth, item_id: str) -> dict:
    whole = (await client.get("/api/v1/home/all", auth=auth)).json()
    return next(i for i in whole["items"] if i["id"] == item_id)


async def test_initialize_names_the_server_couplefins_home() -> None:
    async with mcp_app() as client:
        persons, auth = await setup_and_login(client)
        reader = await agent_token(client, auth, persons[0]["id"], write=False)
        client.cookies.clear()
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
            headers={
                "Accept": "application/json, text/event-stream",
                "MCP-Protocol-Version": "2025-11-25",
            },
            auth=reader,
        )
        assert init.status_code == 200, init.text
        assert init.json()["result"]["serverInfo"]["name"] == "couplefins-home"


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
            "search_items",
            "get_item",
            "list_captures",
            "list_phases",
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
                "update_item",
                item=ref,
                changes={"status": "done"},
                why="done",
                source="photo",
                dry_run=False,
            )
            assert "home:write" in result["error"]

    async def test_agent_token_is_refused_on_money_and_api_v1(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            reader = await agent_token(client, auth, persons[0]["id"], write=False)
            writer = await agent_token(
                client, auth, persons[0]["id"], write=True, name="writer"
            )
            client.cookies.clear()
            assert (
                await client.get("/api/v1/settings/accounts", auth=reader)
            ).status_code == 401
            assert (
                await client.get("/api/ext/v1/money/meta", auth=writer)
            ).status_code == 403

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
            ("update_item", {"changes": {"status": "done"}}),
            ("add_item", {"type": "task", "title": "New"}),
            ("set_item_date", {"kind": "start", "value": "2027-01-04"}),
            ("add_blocker", {"blocker": "W-1"}),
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
                "error": f"This token lacks the home:write scope for {tool}",
                "code": "FORBIDDEN",
            }
            history = await read_history(client, auth, task)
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

    async def test_sync_token_is_refused(self) -> None:
        async with mcp_app() as client:
            _, auth = await setup_and_login(client)
            _, bearer = await create_token(client, auth, name="job", role="sync")
            client.cookies.clear()
            assert (await client.post("/mcp", json={}, auth=bearer)).status_code == 401

    async def test_agent_write_broadcasts_home(self, monkeypatch) -> None:
        from src.infrastructure.events import event_bus as bus

        seen: list[list[tuple[str, object]]] = []
        monkeypatch.setattr(
            bus.event_bus, "broadcast_home", lambda touched: seen.append(list(touched))
        )
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            seen.clear()
            ref = await _ref(client, writer, "Level the base")
            await call(
                client,
                writer,
                "update_item",
                item=ref,
                changes={"status": "on_hold"},
                why="paused",
                source="text 12",
                dry_run=False,
            )
            assert [[kind for kind, _ in touched] for touched in seen] == [["item"]]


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
                "update_item",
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
                for c in await read_history(client, auth, task)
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
                    "update_item",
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
                for c in await read_history(client, auth, task)
                if c["actor_kind"] == "agent"
            ]
            assert sorted(labels) == [("on_hold", "morning-check"), ("open", None)]
            _, sync = await create_token(client, auth, name="sync", role="sync")
            client.cookies.clear()
            export = (await client.get("/api/ext/v1/home/export", auth=sync)).json()
            exported = {
                c["new_value"]: (c["token_name"], c["role"], c["agent_label"])
                for c in export["changes"]
                if c["actor_kind"] == "agent"
            }
            assert exported == {
                "on_hold": ("checker", "agent-write", "morning-check"),
                "open": ("checker", "agent-write", None),
            }
            item = await call(client, writer, "get_item", item=ref)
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
                "update_item",
                item=ref,
                changes={"status": "done"},
                why="w",
                source="photo",
                dry_run=False,
                agent_label=label,
            )
            assert "agent_label" in out["error"]
            history = await read_history(client, auth, task)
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
                "update_item",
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
            before = len(await read_history(client, auth, task))
            out = await call(
                client,
                writer,
                "update_item",
                item=ref,
                changes={"status": "done"},
                why="done",
                source="photo",
            )
            assert out["fields"][0]["outcome"] == "would apply"
            assert len(await read_history(client, auth, task)) == before
            assert (await _item(client, auth, task))["status"] == "open"

    @pytest.mark.parametrize(
        "changes",
        [
            {"status": "done"},
            {"status": "on_hold"},
            {"lead_time_days": 5},
            {"title": "Level it"},
            {"target": "2027-03-01"},
            {"area_key": "yard"},
            {"status": "dropped"},
            {"shared_with": "viewers"},
            {"notes": "Use the long screws"},
        ],
    )
    async def test_every_field_applies_at_once(self, changes: dict) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            _, task = await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            ref = await _ref(client, writer, "Level the base")
            out = await call(
                client,
                writer,
                "update_item",
                item=ref,
                changes=changes,
                why="from a message",
                source="mail 7",
                dry_run=False,
            )
            assert [f["outcome"] for f in out["fields"]] == ["applied"]
            [(field, value)] = changes.items()
            assert (await _item(client, auth, task))[field] == value

    @pytest.mark.parametrize(
        "changes",
        [{"decided_by": "nobody"}, {"owner_person_id": "<alice>"}],
    )
    async def test_a_change_that_breaks_a_rule_is_refused(self, changes: dict) -> None:
        """A decider on a task, or an owner on one, breaks a rule: the call is refused
        and nothing changes."""
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            _, task = await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            before = await read_history(client, auth, task)
            out = await call(
                client, writer, "update_item",
                item=await _ref(client, writer, "Level the base"),
                changes={k: persons[0]["id"] if v == "<alice>" else v
                         for k, v in changes.items()},
                why="w", source="s", dry_run=False,
            )  # fmt: skip
            assert out.get("code") == "VALIDATION_ERROR", out
            assert await read_history(client, auth, task) == before

    async def test_owner_change_on_the_others_project_applies_at_once(self) -> None:
        """Bob's token changes the owner of Alice's project: it applies, and Alice
        can undo it."""
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            project, _ = await _project_with_task(client, auth, persons[0]["id"])
            bobs = await agent_token(client, auth, persons[1]["id"], write=True)
            out = await call(
                client,
                bobs,
                "update_item",
                item=await _ref(client, bobs, "Shed"),
                changes={"owner_person_id": persons[1]["id"]},
                why="asked",
                source="text",
                dry_run=False,
            )
            assert out["fields"][0]["outcome"] == "applied"
            stored = await _item(client, auth, project)
            assert stored["owner_person_id"] == persons[1]["id"]
            assert (await client.get("/api/v1/home/held", auth=auth)).status_code == 404

    async def test_agent_cannot_record_a_decider_as_not_recorded(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            parent = await _ref(client, writer, "Shed")
            for tool, arguments in (
                (
                    "add_item",
                    {
                        "type": "decision",
                        "title": "Which gate",
                        "parent": parent,
                        "fields": {"decided_by": "not_recorded"},
                    },
                ),
                (
                    "update_item",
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
                assert "imported in v1.17" in out["error"]

    async def test_new_items_land_open_and_a_project_is_owned(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            project = await call(
                client,
                writer,
                "add_item",
                type="project",
                title="Gutters",
                why="seen in mail",
                source="mail 3",
                dry_run=False,
            )
            assert project["status"] == "open"
            made = await call(client, writer, "get_item", item=project["ref"])
            assert made["owner"] == persons[0]["name"]
            parent = await _ref(client, writer, "Shed")
            decision = await call(
                client,
                writer,
                "add_item",
                type="decision",
                title="Which gravel",
                parent=parent,
                fields={"owner_person_id": persons[1]["id"]},
                why="list",
                source="order 5",
                dry_run=False,
            )
            assert decision["status"] == "open"
            made = await call(client, writer, "get_item", item=decision["ref"])
            assert made["owner"] == persons[1]["name"]

    @pytest.mark.parametrize(
        "fields",
        [
            {"lead_time_days": 3},
            {"target": "2027-01-01"},
            {"area_key": "yard", "shared_with": "viewers"},
            {"notes": "From the order"},
        ],
    )
    async def test_a_new_item_with_any_field_lands_open(self, fields: dict) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            task = await call(
                client,
                writer,
                "add_item",
                type="task",
                title="Buy gravel",
                parent=await _ref(client, writer, "Shed"),
                fields=fields,
                why="list",
                source="order 5",
                dry_run=False,
            )
            assert task["status"] == "open", task
            stored = await call(client, writer, "get_item", item=task["ref"])
            assert stored["status"] == "open"

    async def test_proposed_is_no_argument(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            out = await call(
                client,
                writer,
                "add_item",
                type="task",
                title="Maybe paint it",
                parent=await _ref(client, writer, "Shed"),
                proposed=True,
                why="a guess from a chat",
                source="text 4",
            )
            assert out["code"] == "VALIDATION_ERROR"
            assert "proposed" in out["error"]

    async def test_the_settle_and_yes_to_all_routes_are_gone(self) -> None:
        async with mcp_app() as client:
            _, auth = await setup_and_login(client)
            for method, path in (
                ("GET", "/api/v1/home/held"),
                ("POST", f"/api/v1/home/changes/{uuid4()}/settle"),
                ("GET", "/api/v1/home/review/agents"),
                ("POST", "/api/v1/home/review/yes-to-all"),
            ):
                response = await client.request(method, path, json={}, auth=auth)
                assert response.status_code in {404, 405}, (path, response.text)


async def _web_item(
    client: AsyncClient, auth: CookieAuth, type_: str, title: str, parent: str, **body
) -> str:
    response = await client.post(
        "/api/v1/home/items",
        json={"type": type_, "title": title, "parent_id": parent, "why": "w", **body},
        auth=auth,
    )
    assert response.status_code == 201, response.text
    return response.json()


class TestStatusMoves:
    """An agent makes every move a person makes; a decision's choice is Choose's."""

    async def test_an_agent_makes_a_persons_moves_and_no_others(self) -> None:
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
                f"/api/v1/home/decisions/{decision}/choose",
                json={"option_ids": [metal], "why": "w"},
                auth=auth,
            )
            assert chose.status_code == 200, chose.text
            await client.post(
                f"/api/v1/home/decisions/{decision}/confirm", json={"why": "w"},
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
                f"/api/v1/home/items/{dropped}",
                json={"changes": {"status": "dropped"}, "why": "no"},
                auth=auth,
            )
            writer = await agent_token(client, auth, alice, write=True)
            client.cookies.clear()
            found = await call(client, writer, "search_items", open_only=False)
            refs = {i["title"]: i["ref"] for i in found["items"]}

            async def move(title: str, status: str) -> dict:
                return await call(
                    client, writer, "update_item", item=refs[title],
                    changes={"status": status}, why="mail says so", source="mail 1",
                    dry_run=False,
                )  # fmt: skip

            for title, status in (("Pick roof", "open"), ("Pick paint", "done")):
                refused = await move(title, status)
                assert "error" in refused, (title, refused)
            for title, status in (
                ("Old idea", "open"),
                ("Maybe paint", "open"),
                ("Level the base", "on_hold"),
                ("Level the base", "dropped"),
            ):
                applied = await move(title, status)
                assert applied["fields"][0]["outcome"] == "applied", (title, applied)
            whole = (await client.get("/api/v1/home/all", auth=auth)).json()
            assert {i["title"]: i["status"] for i in whole["items"]} == {
                "Shed": "open",
                "Level the base": "dropped",
                "Pick roof": "final",
                "Metal": "decided",
                "Shingle": "dropped",
                "Pick paint": "open",
                "Maybe paint": "open",
                "Old idea": "open",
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
                f"/api/v1/home/decisions/{decision}/choose",
                json={"option_ids": [metal], "why": "w"},
                auth=auth,
            )
            patched = await client.patch(
                f"/api/v1/home/items/{decision}",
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
                "/api/v1/home/items",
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
                f"/api/ext/v1/notices/items/{ref}/done",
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
            ("update_item", {"changes": {"asked_on": 5}}, "changes.asked_on"),
            (
                "update_item",
                {"changes": {"lead_time_days": "three"}},
                "changes.lead_time_days",
            ),
            ("update_item", {"changes": {"status": 7}}, "changes.status"),
            (
                "update_item",
                {"changes": {"shared_with": "everyone"}},
                "changes.shared_with",
            ),
            (
                "update_item",
                {"changes": {"miss_cost": ["a"]}},
                "changes.miss_cost",
            ),
            (
                "update_item",
                {"changes": {"parent_id": "W-1"}},
                "changes.parent_id",
            ),
            ("update_item", {"changes": {}}, "changes names at least one field"),
            ("update_item", {"changes": {"title": "x"}, "foo": 1}, "foo"),
            ("add_item", {"type": "task"}, "title"),
            ("set_item_date", {"kind": "start", "value": "next week"}, "value"),
            ("add_blocker", {"blocker": "W-1"}, "item"),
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
                **({} if tool == "add_item" else item), **arguments,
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
                client, writer, "add_item", type="task", title="Gate",
                parent=shed, fields={"title": "Gate"},
            )  # fmt: skip
            assert "once" in twice
            assert "parent" in await self._same_refusal(
                client, writer, "add_item", type="task", title="Gate"
            )
            assert "loop" in await self._same_refusal(
                client, writer, "add_blocker", item=shed, blocker=task
            )
            assert "label" in await self._same_refusal(
                client, writer, "add_blocker", item=task, blocker=shed,
                agent_label="<script>",
            )  # fmt: skip
            assert "under this one are still open" in await self._same_refusal(
                client, writer, "update_item", item=shed,
                changes={"status": "done"},
            )  # fmt: skip
            assert "kind" in await self._same_refusal(
                client, writer, "set_item_date", item=task, kind="someday",
                value="2027-01-01",
            )  # fmt: skip
            captured = await client.post(
                "/api/ext/v1/notices/captures",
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
            before = await client.get("/api/v1/home/all", auth=auth)
            history = await read_history(client, auth, task)
            dry = await call(
                client, writer, "add_item", type="project", title="Gutters",
                fields={"target": "2027-01-01"}, why="w", source="s",
            )  # fmt: skip
            assert dry == {
                "dry_run": True,
                "would_create": "project",
                "status": "open",
            }
            for tool, arguments in (
                ("update_item", {"item": shed, "changes": {"title": "Barn"}}),
                (
                    "set_item_date",
                    {"item": shed, "kind": "start", "value": "2027-01-01"},
                ),
            ):
                out = await call(client, writer, tool, why="w", source="s", **arguments)
                assert out["dry_run"] is True, out
            after = await client.get("/api/v1/home/all", auth=auth)
            assert after.json()["items"] == before.json()["items"]
            assert await read_history(client, auth, task) == history


class TestStaleWrites:
    async def test_an_agents_stale_write_applies_as_a_persons_does(self) -> None:
        """Both keep the value read beside the value replaced."""
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            _, task = await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            ref = await _ref(client, writer, "Level the base")
            # A person changes the status after the agent read it.
            await client.patch(
                f"/api/v1/home/items/{task}",
                json={"changes": {"status": "on_hold"}, "why": "rain"},
                auth=auth,
            )
            stale = await call(
                client,
                writer,
                "update_item",
                item=ref,
                changes={"status": "done"},
                expect={"status": "open"},
                why="done",
                source="photo",
                dry_run=False,
            )
            assert stale["fields"] == [
                {
                    "field": "status",
                    "outcome": "applied",
                    "old": "on_hold",
                    "new": "done",
                }
            ]
            assert (await _item(client, auth, task))["status"] == "done"
            agents = next(
                c
                for c in await read_history(client, auth, task)
                if c["field"] == "status" and c["new_value"] == "done"
            )
            assert (agents["old_value"], agents["value_read"]) == ("on_hold", "open")
            person = await client.patch(
                f"/api/v1/home/items/{task}",
                json={
                    "changes": {"status": "open"},
                    "expect": {"status": "on_hold"},
                    "why": "not dry yet",
                },
                auth=auth,
            )
            assert person.status_code == 200
            change = next(
                c
                for c in await read_history(client, auth, task)
                if c["field"] == "status" and c["new_value"] == "open"
            )
            assert (change["old_value"], change["value_read"]) == ("done", "on_hold")

    async def test_a_stale_date_applies_and_keeps_the_date_read(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            _, task = await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            ref = await _ref(client, writer, "Level the base")
            out = await call(
                client,
                writer,
                "set_item_date",
                item=ref,
                kind="booked",
                value="2027-02-01",
                expect="2027-01-01",
                why="moved",
                source="mail 4",
                dry_run=False,
            )
            assert (out["outcome"], out["old"], out["new"]) == (
                "applied",
                None,
                "2027-02-01",
            )
            dates = (await _item(client, auth, task))["dates"]
            assert dates == [
                {
                    "kind": "booked",
                    "value": "2027-02-01",
                    "source": "mail 4",
                    "confirmed_on": dates[0]["confirmed_on"],
                }
            ]
            booked = next(
                c
                for c in await read_history(client, auth, task)
                if c["field"] == "booked"
            )
            assert booked["value_read"] == "2027-01-01"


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
                "update_item",
                item=ref,
                changes={"status": "on_hold"},
                why="paused",
                source="text",
                dry_run=False,
            )
            [agent_change] = (
                await client.get("/api/v1/home/agent-changes", auth=auth)
            ).json()
            undone = await client.post(
                f"/api/v1/home/changes/{agent_change['id']}/undo", auth=auth
            )
            assert undone.json()["undone"] is True
            assert (await _item(client, auth, task))["status"] == "open"
            await call(
                client,
                writer,
                "update_item",
                item=ref,
                changes={"lead_time_days": 3},
                why="supplier",
                source="quote",
                dry_run=False,
            )
            [later] = (await client.get("/api/v1/home/agent-changes", auth=auth)).json()
            assert later["moved"] == []
            await client.patch(
                f"/api/v1/home/items/{task}",
                json={"changes": {"lead_time_days": 9}, "why": "phoned"},
                auth=auth,
            )
            [moved] = (await client.get("/api/v1/home/agent-changes", auth=auth)).json()
            assert moved["moved"] == [
                {"field": "lead_time_days", "agent_value": "3", "current_value": "9"}
            ]
            kept = await client.post(
                f"/api/v1/home/changes/{later['id']}/undo", auth=auth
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
                "/api/v1/home/parties",
                json={"name": "Roofer", "kind": "firm", "why": "w"},
                auth=auth,
            )
            changes = {
                k: party.json()["id"] if v == "<party>" else v
                for k, v in changes.items()
            }
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            await call(
                client, writer, "update_item",
                item=await _ref(client, writer, "Level the base"), changes=changes,
                why="asked", source="mail", dry_run=False,
            )  # fmt: skip
            [write] = (await client.get("/api/v1/home/agent-changes", auth=auth)).json()
            assert {c["field"] for c in write["changes"]} == set(changes)
            undone = await client.post(
                f"/api/v1/home/changes/{write['id']}/undo", auth=auth
            )
            assert undone.status_code == 200, undone.text
            assert undone.json()["undone"] is True
            item = await _item(client, auth, task)
            assert {k: item[k] for k in changes} == dict.fromkeys(changes)
            assert (
                await client.get("/api/v1/home/agent-changes", auth=auth)
            ).json() == []
            again = await client.post(
                f"/api/v1/home/changes/{write['changes'][-1]['id']}/undo", auth=auth
            )
            assert again.status_code == 422

    async def test_only_the_items_owner_undoes_an_agent_change(self) -> None:
        async with mcp_app() as client:
            persons, alice = await setup_and_login(client)
            bob = await login_as_bob(client)
            await _project_with_task(client, alice, persons[0]["id"])
            writer = await agent_token(client, alice, persons[0]["id"], write=True)
            await call(
                client, writer, "update_item",
                item=await _ref(client, writer, "Level the base"),
                changes={"lead_time_days": 4}, why="w", source="s", dry_run=False,
            )  # fmt: skip
            [change] = (
                await client.get("/api/v1/home/agent-changes", auth=alice)
            ).json()
            assert (
                await client.get("/api/v1/home/agent-changes", auth=bob)
            ).json() == []
            refused = await client.post(
                f"/api/v1/home/changes/{change['id']}/undo", auth=bob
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
                client, writer, "add_item", type="task", title="Haul debris",
                parent=await _ref(client, writer, "Shed"),
                fields={"lead_time_days": 3}, why="list", source="mail", dry_run=False,
            )  # fmt: skip
            assert out["status"] == "open"
            [made] = (await client.get("/api/v1/home/agent-changes", auth=auth)).json()
            assert (made["made"], made["moved"]) == (True, [])
            assert {
                "ref",
                "title",
                "type",
                "parent_id",
                "status",
                "lead_time_days",
            } <= {c["field"] for c in made["changes"]}
            assert (await client.get("/api/v1/home", auth=auth)).json()[
                "agent_changes"
            ] == 1
            undone = await client.post(
                f"/api/v1/home/changes/{made['id']}/undo", auth=auth
            )
            assert undone.json() == {"undone": True}
            whole = (await client.get("/api/v1/home/all", auth=auth)).json()
            item = next(i for i in whole["items"] if i["title"] == "Haul debris")
            assert (item["status"], item["lead_time_days"]) == ("dropped", 3)
            assert (
                await client.get("/api/v1/home/agent-changes", auth=auth)
            ).json() == []
            history = await read_history(client, auth, item["id"])
            assert {c["state"] for c in history if c["actor_kind"] == "agent"} == {
                "undone"
            }
            [drop] = [c for c in history if c["actor_kind"] == "person"]
            assert (drop["field"], drop["new_value"]) == ("status", "dropped")
            from src.application.runner import execute_use_case
            from src.application.use_cases.home.undo import undo_counts

            assert await execute_use_case(undo_counts) == {"checker": 1}

    async def test_a_made_item_changed_since_is_not_undone(self) -> None:
        """After its owner moves an item an agent made, the write shows what moved,
        with no Undo, and an undo writes nothing."""
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            await call(
                client, writer, "add_item", type="task", title="Haul debris",
                parent=await _ref(client, writer, "Shed"),
                why="list", source="mail", dry_run=False,
            )  # fmt: skip
            [made] = (await client.get("/api/v1/home/agent-changes", auth=auth)).json()
            item = made["changes"][0]["record_id"]
            done = await client.patch(
                f"/api/v1/home/items/{item}",
                json={"changes": {"status": "done"}, "why": "Hauled"},
                auth=auth,
            )
            assert done.status_code == 200, done.text
            [moved] = (await client.get("/api/v1/home/agent-changes", auth=auth)).json()
            assert moved["moved"] == [
                {"field": "status", "agent_value": "Open", "current_value": "Done"}
            ]
            kept = await client.post(
                f"/api/v1/home/changes/{made['id']}/undo", auth=auth
            )
            assert kept.json() == {"undone": False}
            assert (await _item(client, auth, item))["status"] == "done"

    async def test_an_agents_proposal_is_a_proposal_not_an_agent_change(
        self,
    ) -> None:
        """An item an agent made as Proposed before v1.19.0 waits under the reader's
        proposals only: the review list and the first view's count leave it out,
        before and after its owner says yes."""
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            project, _ = await _project_with_task(client, auth, persons[0]["id"])
            made = await _legacy_proposal(
                persons[0]["id"], "task", "Haul debris", project
            )
            view = (await client.get("/api/v1/home", auth=auth)).json()
            [line] = [
                line for line in view["needs_you"] if line["title"] == "Haul debris"
            ]
            assert line["id"] == made
            assert line["can_answer"] is True
            assert view["agent_changes"] == 0
            assert (
                await client.get("/api/v1/home/agent-changes", auth=auth)
            ).json() == []
            yes = await client.patch(
                f"/api/v1/home/items/{line['id']}",
                json={"changes": {"status": "open"}, "why": "Yes"},
                auth=auth,
            )
            assert yes.status_code == 200, yes.text
            assert (
                await client.get("/api/v1/home/agent-changes", auth=auth)
            ).json() == []
            assert (await client.get("/api/v1/home", auth=auth)).json()[
                "agent_changes"
            ] == 0

    @pytest.mark.parametrize(("status", "owned"), [("open", True), ("dropped", False)])
    async def test_an_agent_answers_a_proposal_at_once(
        self, status: str, owned: bool
    ) -> None:
        """An agent opens or drops a Proposed project; one it opens with no owner is
        owned by the person its token acts for."""
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            made = await _legacy_proposal(persons[0]["id"], "project", "Gutters", None)
            writer = await agent_token(client, auth, persons[1]["id"], write=True)
            out = await call(
                client, writer, "update_item",
                item=await _ref(client, writer, "Gutters"),
                changes={"status": status}, why="Bob said so", source="chat",
                dry_run=False,
            )  # fmt: skip
            assert out["fields"][0]["outcome"] == "applied", out
            stored = await _item(client, auth, made)
            assert stored["status"] == status
            assert stored["owner_person_id"] == (persons[1]["id"] if owned else None)

    async def test_an_agents_new_item_from_a_capture_undoes_as_one(self) -> None:
        """An item an agent filed from a capture lands open as one agent change;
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
            [write] = (await client.get("/api/v1/home/agent-changes", auth=auth)).json()
            assert write["made"] is True
            whole = (await client.get("/api/v1/home/all", auth=auth)).json()
            item = next(i for i in whole["items"] if i["title"] == "Paint the shed")
            assert item["status"] == "open"
            filing = next(
                c
                for c in await read_history(client, auth, item["id"])
                if c["field"] == "capture"
            )
            undone = await client.post(
                f"/api/v1/home/changes/{filing['id']}/undo", auth=auth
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
                f"/api/v1/home/items/{item}", json=no, auth=await login_as_bob(client)
            )
            assert answered.status_code == 200, answered.text
            assert (await _item(client, auth, item))["status"] == "dropped"
            assert await _filed_as(client, auth, capture) is None
            view = (await client.get("/api/v1/home", auth=auth)).json()
            assert [c["text"] for c in view["captures"]] == ["Paint the shed"]
            history = await read_history(client, auth, item)
            assert {
                (c["field"], c["new_value"])
                for c in history
                if c["actor_kind"] == "person" and c["why"] == "No"
            } == {("status", "dropped"), ("capture", None)}
            assert {
                c["id"]
                for c in await read_history(client, auth, capture)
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
                f"/api/v1/home/items/{item}",
                json={"changes": {"status": "open"}, "why": "Yes"},
                auth=auth,
            )
            assert yes.status_code == 200, yes.text
            assert await _filed_as(client, auth, capture) is not None
            view = (await client.get("/api/v1/home", auth=auth)).json()
            assert view["captures"] == []

    async def test_one_write_to_two_fields_is_one_change(self) -> None:
        async with mcp_app() as client:
            persons, auth = await setup_and_login(client)
            _, task = await _project_with_task(client, auth, persons[0]["id"])
            writer = await agent_token(client, auth, persons[0]["id"], write=True)
            await call(
                client, writer, "update_item",
                item=await _ref(client, writer, "Level the base"),
                changes={"lead_time_days": 4, "status": "on_hold"},
                why="w", source="s", dry_run=False,
            )  # fmt: skip
            [write] = (await client.get("/api/v1/home/agent-changes", auth=auth)).json()
            assert write["made"] is False
            assert {c["field"] for c in write["changes"]} == {
                "lead_time_days",
                "status",
            }
            undone = await client.post(
                f"/api/v1/home/changes/{write['id']}/undo", auth=auth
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
        "/api/ext/v1/notices/captures",
        json={"person_id": person, "event_id": str(uuid4()), "text": text, "at": NOW},
        auth=sync,
    )
    assert response.status_code == 200, response.text
    return response.json()["id"]


async def _file_as_agent(
    client: AsyncClient, auth: CookieAuth, person: str, capture: str
) -> str:
    """An agent files the capture as a new task, then a person makes it Proposed, as
    an agent's filing landed before v1.19.0; its id."""
    writer = await agent_token(client, auth, person, write=True)
    await call(
        client, writer, "file_capture", capture=capture, type="task",
        title="Paint the shed", parent=await _ref(client, writer, "Shed"),
        why="From the notice", dry_run=False,
    )  # fmt: skip
    item = next(
        i
        for i in (await client.get("/api/v1/home/all", auth=auth)).json()["items"]
        if i["title"] == "Paint the shed"
    )
    assert item["status"] == "open"
    proposed = await client.patch(
        f"/api/v1/home/items/{item['id']}",
        json={"changes": {"status": "proposed"}, "why": "As it landed before"},
        auth=auth,
    )
    assert proposed.status_code == 200, proposed.text
    return item["id"]


async def _legacy_proposal(
    for_person: str, type_: ItemType, title: str, parent: str | None
) -> str:
    """An item an agent made Proposed, as agents' new items landed before v1.19.0."""
    principal = ServicePrincipal(
        name="checker",
        role="agent-write",
        for_person_id=UUID(for_person),
        expires_at=datetime(2027, 6, 1, tzinfo=UTC),
        expiring_soon=False,
    )
    item = await execute_use_case(
        create_item,
        CreateItemCommand(
            type=type_,
            title=title,
            parent_id=UUID(parent) if parent else None,
            ctx=WriteContext(Actor.agent(principal, None), why="w", source="s"),
            status="proposed",
        ),
    )
    return str(item.id)


async def _filed_as(client: AsyncClient, auth: CookieAuth, capture: str) -> str | None:
    _, sync = await create_token(client, auth, name=f"read-{uuid4().hex}", role="sync")
    export = (await client.get("/api/ext/v1/home/export", auth=sync)).json()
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
                "error": "This token lacks the home:write scope for file_capture",
                "code": "FORBIDDEN",
            }

    async def test_files_into_a_new_item_open(self) -> None:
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
                "status": "open",
            }
            assert len((await call(client, writer, "list_captures"))["captures"]) == 1
            out = await call(client, writer, "file_capture", **args, dry_run=False)
            assert (out["new"], out["status"]) == (True, "open")
            assert await call(client, writer, "list_captures") == {"captures": []}
            assert await _filed_as(client, auth, capture) == out["ref"]
            item = await call(client, writer, "get_item", item=out["ref"])
            assert item["status"] == "open"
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
                "url": out["url"],
                "undo_url": "/home/review",
            }
            assert out["url"].startswith("/home/projects/")
            [change] = [
                c
                for c in await read_history(client, auth, task)
                if c["field"] == "capture"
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
                await client.get("/api/v1/home/agent-changes", auth=auth)
            ).json()
            assert [c["field"] for c in filing["changes"]] == ["capture"]
            undone = await client.post(
                f"/api/v1/home/changes/{filing['id']}/undo", auth=auth
            )
            assert undone.json()["undone"] is True
            assert await _filed_as(client, auth, capture) is None
            view = (await client.get("/api/v1/home", auth=auth)).json()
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
            history = await read_history(client, auth, task)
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


class TestOnTheOtherOwnersItem:
    """Alice's agent changes a task under Bob's project: it applies at once, and Bob
    sees it on his review page and undoes it."""

    async def test_alices_agent_changes_bobs_task_at_once(self) -> None:
        async with mcp_app() as client:
            persons, alice = await setup_and_login(client)
            alice_id, bob_id = persons[0]["id"], persons[1]["id"]
            bob = await login_as_bob(client)
            _, task = await _project_with_task(client, alice, bob_id)
            writer = await agent_token(client, alice, alice_id, write=True)
            await client.patch(
                f"/api/v1/home/items/{task}",
                json={"changes": {"status": "on_hold"}, "why": "rain"},
                auth=bob,
            )
            out = await call(
                client, writer, "update_item",
                item=await _ref(client, writer, "Level the base"),
                changes={"status": "done", "title": "Level the pad"},
                expect={"status": "open"},
                why="photo of the base", source="photo", dry_run=False,
            )  # fmt: skip
            assert [f["outcome"] for f in out["fields"]] == ["applied", "applied"]
            item = await _item(client, bob, task)
            assert (item["status"], item["title"]) == ("done", "Level the pad")
            [change] = (await client.get("/api/v1/home/agent-changes", auth=bob)).json()
            assert {c["field"] for c in change["changes"]} == {"status", "title"}

    async def test_bob_undoes_an_agent_change_on_his_item(self) -> None:
        async with mcp_app() as client:
            persons, alice = await setup_and_login(client)
            alice_id, bob_id = persons[0]["id"], persons[1]["id"]
            bob = await login_as_bob(client)
            _, task = await _project_with_task(client, alice, bob_id)
            writer = await agent_token(client, alice, alice_id, write=True)
            await call(
                client, writer, "update_item",
                item=await _ref(client, writer, "Level the base"),
                changes={"status": "on_hold"}, why="rain", source="text",
                dry_run=False,
            )  # fmt: skip
            assert (
                await client.get("/api/v1/home/agent-changes", auth=alice)
            ).json() == []
            [change] = (await client.get("/api/v1/home/agent-changes", auth=bob)).json()
            undone = await client.post(
                f"/api/v1/home/changes/{change['id']}/undo", auth=bob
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
            made = {}
            for title in ("Gutters", "Skylight"):
                made[title] = await _legacy_proposal(alice_id, "project", title, None)
            whole = (await client.get("/api/v1/home/all", auth=bob)).json()
            ids = {i["title"]: i["id"] for i in whole["items"]}
            view = (await client.get("/api/v1/home", auth=bob)).json()
            assert {
                x["title"]: x["can_answer"]
                for x in view["needs_you"]
                if x["title"] in ids
            } == {"Gutters": True, "Skylight": True}
            for title, status in (("Gutters", "open"), ("Skylight", "dropped")):
                said = await client.patch(
                    f"/api/v1/home/items/{ids[title]}",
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
            missing = await client.get(f"/api/v1/home/projects/{task}", auth=alice)
            assert missing.status_code == 404
