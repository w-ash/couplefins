"""Helpers for home integration tests: the Home API as Alice."""

from typing import Any
from uuid import UUID

from httpx import AsyncClient, Response

from src.application.chat.pending_actions import PendingAction, pending_action_store
from src.application.chat.protocols import ToolContext
from src.application.runner import execute_use_case
from src.domain.entities.person import Person
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from tests.fixtures.fake_llm_client import make_tool_context
from tests.integration.api._tokens import Bearer, create_token
from tests.integration.conftest import CookieAuth, Couple

WHY = "Testing the home records"


class HomeApi:
    """``/api/v1/home`` as Alice. Each write says why; creates return the new id."""

    def __init__(self, client: AsyncClient, couple: Couple) -> None:
        self.client = client
        self.auth = couple.alice
        self.alice_id = couple.alice_id
        self.bob_id = couple.bob_id

    async def post(self, path: str, body: dict[str, Any]) -> Response:
        return await self.client.post(
            f"/api/v1/home{path}", json={"why": WHY, **body}, auth=self.auth
        )

    async def get(self, path: str) -> Any:
        response = await self.client.get(f"/api/v1/home{path}", auth=self.auth)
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

    async def add_blocker(self, item: str, blocker: str) -> Response:
        return await self.post(f"/items/{item}/blockers", {"blocker_id": blocker})

    async def set_date(
        self,
        item: str,
        kind: str,
        value: str | None,
        confirmed_on: str | None = None,
    ) -> None:
        response = await self.client.put(
            f"/api/v1/home/items/{item}/dates/{kind}",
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

    async def get_all(self) -> dict[str, Any]:
        return await self.get("/all")

    async def items(self) -> dict[str, dict[str, Any]]:
        """Every item in the home read, by id."""
        return {i["id"]: i for i in (await self.get_all())["items"]}

    async def history(self, record_id: str) -> list[dict[str, Any]]:
        return await read_history(self.client, self.auth, record_id)

    async def ref(self, item_id: str) -> str:
        """An item's ref, from the change that gave it one (pages never show it)."""
        found = [c for c in await self.history(item_id) if c["field"] == "ref"]
        return found[0]["new_value"]


async def read_history(
    client: AsyncClient, auth: CookieAuth, record_id: str
) -> list[dict[str, Any]]:
    """A record's field changes, newest first, from the entries of its history."""
    response = await client.get(f"/api/v1/home/records/{record_id}/history", auth=auth)
    return [c for e in response.json()["entries"] for c in e["changes"]]


def error_code(response: Response) -> str:
    return response.json()["error"]["code"]


async def sync_token(home: HomeApi) -> Bearer:
    """A sync job's token, as the export and notices read with."""
    _, bearer = await create_token(
        home.client, home.auth, name="sync", role="sync", expires="365d"
    )
    return bearer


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
