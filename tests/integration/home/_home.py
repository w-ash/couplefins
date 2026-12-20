"""Helpers for home integration tests: the Home API as Alice."""

from typing import Any
from uuid import UUID

from attrs import asdict
from httpx import AsyncClient, Response
from pydantic_core import to_jsonable_python

from src.application.chat.pending_actions import PendingAction, pending_action_store
from src.application.chat.protocols import ToolContext
from src.application.runner import execute_use_case
from src.application.use_cases.home.first_view import FirstView, first_view
from src.application.use_cases.home.history import (
    ReviewedWrite,
    log_words,
    review_words,
)
from src.application.use_cases.home.reads import HomeRead, read_home
from src.application.use_cases.home.undo import agent_changes_for
from src.domain.entities.home import Item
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

    async def get(self, path: str, **params: Any) -> Any:
        # Given params replace a query in `path`, so with none it stays.
        response = await self.client.get(
            f"/api/v1/home{path}", params=params or None, auth=self.auth
        )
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
        return response.json()["id"]

    async def party(self, name: str, kind: str = "firm", **fields: object) -> str:
        response = await self.post(
            "/parties", {"name": name, "kind": kind, "fields": fields}
        )
        assert response.status_code == 201, response.text
        return response.json()["id"]

    async def place(self, name: str, **fields: object) -> str:
        response = await self.post("/places", {"name": name, "fields": fields})
        assert response.status_code == 201, response.text
        return response.json()["id"]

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

    async def items(self) -> dict[str, dict[str, Any]]:
        """Every item in the home read, by id."""
        return {i["id"]: i for i in (await read_all())["items"]}

    async def history(self, record_id: str) -> list[dict[str, Any]]:
        return await read_history(self.client, self.auth, record_id)

    async def ref(self, item_id: str) -> str:
        """An item's ref, from the change that gave it one (pages never show it)."""
        found = [c for c in await self.history(item_id) if c["field"] == "ref"]
        return found[0]["new_value"]


def _item(read: HomeRead, item: Item) -> dict[str, Any]:
    """The item's stored fields, its computed state, its dates, and its links."""
    view = read.views[item.id]
    settled = read.settled.get(item.id)
    return asdict(item) | {
        "state": view.state,
        "flag": view.note,
        "health": view.health,
        "forecast": view.forecast,
        "undated": view.undated,
        "decide_by": view.decide_by,
        "starts_after": view.starts_after,
        "resolved": item.is_resolved,
        "settled_by": settled.settled_by if settled else [],
        "dates": [
            asdict(d, filter=lambda a, _: a.name not in {"id", "item_id"})
            for d in read.home.dates.get(item.id, {}).values()
        ],
        "blocker_ids": [b.blocker_id for b in read.blockers if b.item_id == item.id],
        "place_ids": [p.place_id for p in read.item_places if p.item_id == item.id],
    }


async def read_all() -> dict[str, Any]:
    """Every current item with its computed state, and the active blockers, parties,
    and places, as JSON values, from the read every Home page builds on."""
    read = await execute_use_case(read_home)
    return to_jsonable_python(
        {
            "items": [_item(read, i) for i in read.items.values()],
            "blockers": read.blockers,
            "parties": list(read.parties.values()),
            "places": list(read.places.values()),
        },
        fallback=asdict,
    )


async def agent_changes(person_id: str) -> list[dict[str, Any]]:
    """The agent writes the person reviews, newest first, as JSON values: ``id`` is the
    first change's, the one its undo names."""

    async def reviewed(uow: UnitOfWorkProtocol) -> list[ReviewedWrite]:
        words = await log_words(uow)
        agents = await uow.changes.list_by_actor("agent")
        items = {i.id: i for i in await uow.items.list_all()}
        writes = await agent_changes_for(uow, UUID(person_id), agents, items)
        return [review_words(words, w) for w in writes]

    return to_jsonable_python(
        [
            {
                "id": r.write.changes[0].id,
                "made": r.write.made,
                "undoable": r.write.undoable,
                "words": r.words,
                "author": r.author,
                "changes": r.write.changes,
                "moved": r.moved,
            }
            for r in await execute_use_case(reviewed)
        ],
        fallback=asdict,
    )


async def first_view_of(person_id: str) -> FirstView:
    async def view(uow: UnitOfWorkProtocol) -> FirstView:
        return await first_view(uow, UUID(person_id), await read_home(uow))

    return await execute_use_case(view)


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
