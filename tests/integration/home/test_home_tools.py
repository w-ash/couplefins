"""Home tools: Ask chat reads and changes an item with confirmation; the stdio MCP
server lists no home tool."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import anyio
from mcp import ClientSession
from mcp.shared.memory import create_client_server_memory_streams

from src.application.chat.home_tools import (
    handle_add_work_item,
    handle_get_work_item,
    handle_update_work_item,
)
from src.application.chat.registry import REGISTRY
from src.interface.mcp import server
from tests.integration.home._home import HomeApi, chat_as_alice, confirm


async def test_chat_reads_and_changes_an_item_with_confirmation(
    home: HomeApi,
) -> None:
    ctx = await chat_as_alice()
    proposal = await handle_add_work_item(
        {"type": "project", "title": "Fence", "owner": "Alice", "why": "Asked"}, ctx
    )
    created = await confirm(proposal, ctx).run()
    ref = str(created["ref"])

    read = await handle_get_work_item({"item": ref}, ctx)
    assert (read["ref"], read["title"], read["owner"]) == (ref, "Fence", "Alice")

    proposal = await handle_update_work_item(
        {"item": ref, "title": "Fence and gate", "owner": "Bob", "why": "Bob's job"},
        ctx,
    )
    assert "Fence and gate" in str(proposal["description"])
    unchanged = await handle_get_work_item({"item": ref}, ctx)
    assert unchanged["title"] == "Fence"

    done = await confirm(proposal, ctx).run()

    assert done["status"] == "confirmed"
    after = await handle_get_work_item({"item": ref}, ctx)
    assert (after["title"], after["owner"]) == ("Fence and gate", "Bob")
    (project,) = (await home.items()).keys()
    changes = await home.history(project)
    latest = {c["field"]: c for c in reversed(changes)}  # newest wins
    assert latest["title"]["channel"] == "chat"
    assert latest["title"]["why"] == "Bob's job"
    assert latest["title"]["person_id"] == home.alice_id
    assert latest["owner_person_id"]["new_value"] == home.bob_id


@asynccontextmanager
async def _mcp_client() -> AsyncGenerator[ClientSession]:
    built = server.build_server("Alice")
    async with (
        create_client_server_memory_streams() as (client_io, server_io),
        anyio.create_task_group() as tg,
    ):
        tg.start_soon(
            lambda: built.run(
                server_io[0], server_io[1], built.create_initialization_options()
            )
        )
        async with ClientSession(client_io[0], client_io[1]) as session:
            await session.initialize()
            yield session
        tg.cancel_scope.cancel()


async def test_stdio_mcp_server_lists_no_home_tool() -> None:
    home_tool_names = {s.name for s in REGISTRY if s.home_tool}
    assert {"search_work", "get_work_item", "update_work_item"} <= home_tool_names

    async with _mcp_client() as session:
        listed = await session.list_tools()

    names = {t.name for t in listed.tools}
    assert names
    assert not names & home_tool_names
