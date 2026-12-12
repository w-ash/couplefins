"""Helpers for work tracker integration tests: the Work API as Alice, and the importer."""

from collections.abc import Generator
from contextlib import contextmanager
import os
from typing import Any
from uuid import UUID

from httpx import AsyncClient, Response

from src.application.chat.pending_actions import PendingAction, pending_action_store
from src.application.chat.protocols import ToolContext
from src.application.runner import execute_use_case
from src.config.settings import get_settings
from src.domain.entities.person import Person
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from tests.fixtures.fake_llm_client import make_tool_context
from tests.integration.api._tokens import Bearer, create_token
from tests.integration.conftest import Couple

WHY = "Testing the tracker"


class WorkApi:
    """``/api/v1/work`` as Alice. Each write says why; creates return the new id."""

    def __init__(self, client: AsyncClient, couple: Couple) -> None:
        self.client = client
        self.auth = couple.alice
        self.alice_id = couple.alice_id
        self.bob_id = couple.bob_id

    async def post(self, path: str, body: dict[str, Any]) -> Response:
        return await self.client.post(
            f"/api/v1/work{path}", json={"why": WHY, **body}, auth=self.auth
        )

    async def get(self, path: str) -> Any:
        response = await self.client.get(f"/api/v1/work{path}", auth=self.auth)
        assert response.status_code == 200, response.text
        return response.json()

    async def create(
        self,
        type_: str,
        title: str,
        parent: str | None = None,
        status: str = "open",
        **fields: Any,
    ) -> str:
        if type_ in {"project", "decision"} and status != "proposed":
            fields.setdefault("owner_person_id", self.alice_id)
        response = await self.post(
            "/items",
            {
                "type": type_,
                "title": title,
                "parent_id": parent,
                "status": status,
                "fields": fields,
            },
        )
        assert response.status_code == 201, response.text
        return response.json()

    async def link(self, item: str, blocker: str) -> Response:
        return await self.post(f"/items/{item}/links", {"blocker_id": blocker})

    async def set_date(
        self,
        item: str,
        kind: str,
        value: str | None,
        confirmed_on: str | None = None,
    ) -> None:
        response = await self.client.put(
            f"/api/v1/work/items/{item}/dates/{kind}",
            json={
                "why": WHY,
                "value": value,
                "source": "email",
                "confirmed_on": confirmed_on,
            },
            auth=self.auth,
        )
        assert response.status_code == 200, response.text

    async def choose(self, decision: str, *options: str) -> Response:
        return await self.post(
            f"/decisions/{decision}/choose", {"option_ids": list(options)}
        )

    async def tracker(self) -> dict[str, Any]:
        return await self.get("/tracker")

    async def items(self) -> dict[str, dict[str, Any]]:
        """Every item in the tracker read, by id."""
        return {i["id"]: i for i in (await self.tracker())["items"]}

    async def history(self, record_id: str) -> list[dict[str, Any]]:
        return await self.get(f"/records/{record_id}/history")

    async def ref(self, item_id: str) -> str:
        """An item's ref, from the change that gave it one (pages never show it)."""
        found = [c for c in await self.history(item_id) if c["field"] == "ref"]
        return found[0]["new_value"]


def error_code(response: Response) -> str:
    return response.json()["error"]["code"]


async def importer_token(work: WorkApi) -> Bearer:
    """An importer token; the client's session cookie is cleared so only it applies."""
    _, bearer = await create_token(
        work.client, work.auth, name="importer", role="importer", expires="7d"
    )
    work.client.cookies.clear()
    return bearer


async def sync_token(work: WorkApi) -> Bearer:
    """A sync job's token, as the export and notices read with."""
    _, bearer = await create_token(
        work.client, work.auth, name="sync", role="sync", expires="365d"
    )
    return bearer


@contextmanager
def tracker_closed() -> Generator[None]:
    """The tracker closed, as the import needs it, then as it was."""
    was = os.environ.get("TRACKER__OPEN", "true")
    os.environ["TRACKER__OPEN"] = "false"
    get_settings.cache_clear()
    try:
        yield
    finally:
        os.environ["TRACKER__OPEN"] = was
        get_settings.cache_clear()


async def send_import(
    client: AsyncClient, bearer: Bearer, batch: dict[str, Any]
) -> Response:
    """Send one import batch with the tracker closed, as before the cutover."""
    with tracker_closed():
        return await client.post("/api/ext/v1/tracker/import", json=batch, auth=bearer)


async def read_checks(client: AsyncClient, bearer: Bearer) -> dict[str, Any]:
    response = await client.get("/api/ext/v1/tracker/checks", auth=bearer)
    assert response.status_code == 200, response.text
    return response.json()


async def chat_as_alice() -> ToolContext:
    """A chat tool context for Alice, with both people."""

    async def persons(uow: UnitOfWorkProtocol) -> list[Person]:
        async with uow:
            return await uow.persons.get_all()

    everyone = await execute_use_case(persons)
    alice = next(p for p in everyone if p.name == "Alice")
    return make_tool_context(alice, everyone)


def confirm(proposal: dict[str, object], ctx: ToolContext) -> PendingAction:
    """The person confirms the card: claim the pending action as the executor would."""
    assert proposal["status"] == "pending_confirmation"
    return pending_action_store.claim(
        UUID(str(proposal["action_id"])), ctx.current_user.id
    )
