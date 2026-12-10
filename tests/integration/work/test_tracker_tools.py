"""Tracker tools: Ask chat reads and changes an item with confirmation; the stdio MCP
server lists no tracker tool."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from uuid import UUID

import anyio
from mcp import ClientSession
from mcp.shared.memory import create_client_server_memory_streams

from src.application.chat.pending_actions import PendingAction, pending_action_store
from src.application.chat.protocols import ToolContext
from src.application.chat.registry import REGISTRY
from src.application.chat.tracker_tools import (
    exec_add_work_item,
    exec_update_work_item,
    handle_add_work_item,
    handle_get_work_item,
    handle_update_work_item,
)
from src.application.runner import execute_use_case
from src.domain.entities.person import Person
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.interface.mcp import server
from tests.fixtures.fake_llm_client import make_tool_context
from tests.integration.work._work import WorkApi


async def _chat_as_alice() -> ToolContext:
    async def persons(uow: UnitOfWorkProtocol) -> list[Person]:
        async with uow:
            return await uow.persons.get_all()

    everyone = await execute_use_case(persons)
    alice = next(p for p in everyone if p.name == "Alice")
    return make_tool_context(alice, everyone)


def _confirm(proposal: dict[str, object], ctx: ToolContext) -> PendingAction:
    """The person confirms the card: claim the pending action as the executor would."""
    assert proposal["status"] == "pending_confirmation"
    return pending_action_store.claim(
        UUID(str(proposal["action_id"])), ctx.current_user.id
    )


async def test_chat_reads_and_changes_an_item_with_confirmation(
    work: WorkApi,
) -> None:
    ctx = await _chat_as_alice()
    proposal = await handle_add_work_item(
        {"type": "project", "title": "Fence", "owner": "Alice", "why": "Asked"}, ctx
    )
    created = await exec_add_work_item(_confirm(proposal, ctx), ctx.current_user)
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

    done = await exec_update_work_item(_confirm(proposal, ctx), ctx.current_user)

    assert done["status"] == "confirmed"
    after = await handle_get_work_item({"item": ref}, ctx)
    assert (after["title"], after["owner"]) == ("Fence and gate", "Bob")
    (project,) = (await work.items()).keys()
    changes = await work.history(project)
    latest = {c["field"]: c for c in reversed(changes)}  # newest wins
    assert latest["title"]["channel"] == "chat"
    assert latest["title"]["why"] == "Bob's job"
    assert latest["title"]["person_id"] == work.alice_id
    assert latest["owner_person_id"]["new_value"] == work.bob_id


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


async def test_stdio_mcp_server_lists_no_tracker_tool() -> None:
    tracker = {s.name for s in REGISTRY if s.tracker}
    assert {"search_work", "get_work_item", "update_work_item"} <= tracker

    async with _mcp_client() as session:
        listed = await session.list_tools()

    names = {t.name for t in listed.tools}
    assert names
    assert not names & tracker
