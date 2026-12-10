"""Helpers for work tracker integration tests: the Work API as Alice, and the importer."""

from typing import Any

from httpx import AsyncClient, Response

from tests.integration.api._tokens import Bearer, create_token
from tests.integration.conftest import CookieAuth

WHY = "Testing the tracker"


class WorkApi:
    """``/api/v1/work`` as Alice. Each write says why; creates return the new id."""

    def __init__(
        self, client: AsyncClient, auth: CookieAuth, persons: list[dict[str, Any]]
    ) -> None:
        self.client = client
        self.auth = auth
        self.alice_id: str = persons[0]["id"]
        self.bob_id: str = persons[1]["id"]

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


async def send_import(
    client: AsyncClient, bearer: Bearer, batch: dict[str, Any]
) -> Response:
    return await client.post("/api/ext/v1/tracker/import", json=batch, auth=bearer)


async def read_checks(client: AsyncClient, bearer: Bearer) -> dict[str, Any]:
    response = await client.get("/api/ext/v1/tracker/checks", auth=bearer)
    assert response.status_code == 200, response.text
    return response.json()
