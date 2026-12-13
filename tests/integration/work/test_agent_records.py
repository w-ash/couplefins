"""v1.18.0: agents add and change parties and places, and put items at places."""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from httpx import AsyncClient
import pytest

from src.application.runner import execute_use_case
from src.application.use_cases._shared.tracker_writes import Actor, WriteContext
from src.application.use_cases.service_tokens import ServicePrincipal
from src.application.use_cases.work.agent_writes import (
    AgentRecordCommand,
    agent_set_party,
    agent_set_place,
)
from src.domain.exceptions import ValidationError
from tests.integration.api._tokens import Bearer
from tests.integration.conftest import CookieAuth, setup_and_login
from tests.integration.work.test_agent_face import agent_token, call, mcp_app

SAID = {"why": "Named in the quote", "source": "email 42", "dry_run": False}


async def _setup(client: AsyncClient) -> tuple[CookieAuth, Bearer, str]:
    """Alice's writer token and a task's ref under a project she owns."""
    persons, auth = await setup_and_login(client)
    alice = persons[0]["id"]
    project = await client.post(
        "/api/v1/work/items",
        json={
            "type": "project",
            "title": "Shed",
            "why": "start",
            "fields": {"owner_person_id": alice},
        },
        auth=auth,
    )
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
    writer = await agent_token(client, auth, alice, write=True)
    found = await call(client, writer, "search_work", query="Level the base")
    return auth, writer, found["items"][0]["ref"]


async def _tracker(client: AsyncClient, auth: CookieAuth) -> dict[str, Any]:
    """The tracker as the Work pages read it, without the time it was read."""
    read = (await client.get("/api/v1/work/tracker", auth=auth)).json()
    read.pop("as_of")
    return read


async def _history(client: AsyncClient, auth: CookieAuth, record_id: str) -> list:
    return (
        await client.get(f"/api/v1/work/records/{record_id}/history", auth=auth)
    ).json()


class TestParties:
    async def test_adds_a_party_at_once_with_its_change_record(self) -> None:
        async with mcp_app() as client:
            auth, writer, _ = await _setup(client)
            group = await call(
                client, writer, "set_work_party", name="Builders", kind="group", **SAID
            )
            added = await call(
                client, writer, "set_work_party", name="Oak Fence Co", kind="firm",
                other_names=["Oak Fencing"], member_of="builders",
                agent_label="morning-check", **SAID,
            )  # fmt: skip
            assert added["added"] is True
            party = added["party"]
            assert party["name"] == "Oak Fence Co"
            assert party["other_names"] == ["Oak Fencing"]
            assert party["member_of"] == {
                "id": group["party"]["id"],
                "name": "Builders",
            }
            stored = {p["id"]: p for p in (await _tracker(client, auth))["parties"]}
            assert stored[party["id"]]["kind"] == "firm"
            history = await _history(client, auth, party["id"])
            assert {c["field"] for c in history} >= {"name", "kind", "member_of_id"}
            assert {
                (c["actor_kind"], c["source"], c["why"], c["agent_label"])
                for c in history
            } == {("agent", "email 42", "Named in the quote", "morning-check")}

    async def test_changes_only_the_named_fields(self) -> None:
        async with mcp_app() as client:
            auth, writer, _ = await _setup(client)
            added = await call(
                client, writer, "set_work_party", name="Oak Fence Co", kind="firm",
                other_names=["Oak Fencing"], **SAID,
            )  # fmt: skip
            party_id = added["party"]["id"]
            changed = await call(
                client, writer, "set_work_party", party="oak fencing",
                name="Oak Fence Company", **SAID,
            )  # fmt: skip
            assert changed["added"] is False
            assert changed["party"]["id"] == party_id
            assert changed["party"]["other_names"] == ["Oak Fencing"]
            history = await _history(client, auth, party_id)
            renamed = [c for c in history if c["old_value"] is not None]
            assert [(c["field"], c["new_value"]) for c in renamed] == [
                ("name", "Oak Fence Company")
            ]

    async def test_a_name_in_use_is_refused_with_its_id(self) -> None:
        async with mcp_app() as client:
            auth, writer, _ = await _setup(client)
            first = await call(
                client, writer, "set_work_party", name="Oak Fence Co", kind="firm",
                other_names=["Oak Fencing"], **SAID,
            )  # fmt: skip
            again = await call(
                client, writer, "set_work_party", name=" oak fencing ", kind="firm",
                **SAID,
            )  # fmt: skip
            assert again["code"] == "VALIDATION_ERROR"
            assert first["party"]["id"] in again["error"]
            other = await call(
                client, writer, "set_work_party", name="Pine Ltd", kind="firm", **SAID
            )
            renamed = await call(
                client, writer, "set_work_party", party=other["party"]["id"],
                other_names=["Oak Fence Co"], **SAID,
            )  # fmt: skip
            assert renamed["code"] == "VALIDATION_ERROR"
            assert len((await _tracker(client, auth))["parties"]) == 2

    async def test_a_group_inside_itself_is_refused(self) -> None:
        async with mcp_app() as client:
            _, writer, _ = await _setup(client)
            await call(
                client, writer, "set_work_party", name="Crew", kind="group", **SAID
            )
            await call(
                client, writer, "set_work_party", name="Team", kind="group",
                member_of="Crew", **SAID,
            )  # fmt: skip
            looped = await call(
                client, writer, "set_work_party", party="Crew", member_of="Team",
                **SAID,
            )  # fmt: skip
            assert looped["code"] == "VALIDATION_ERROR"
            assert "inside itself" in looped["error"]

    async def test_a_shared_name_asks_for_the_id(self) -> None:
        async with mcp_app() as client:
            auth, writer, _ = await _setup(client)
            for name in ("Alex Smith", "Alex Smyth"):
                response = await client.post(
                    "/api/v1/work/parties",
                    json={
                        "name": name,
                        "kind": "person",
                        "why": "w",
                        "fields": {"other_names": ["Alex"]},
                    },
                    auth=auth,
                )
                assert response.status_code == 201, response.text
            out = await call(
                client, writer, "set_work_party", party="Alex", kind="firm", **SAID
            )
            assert out["code"] == "VALIDATION_ERROR"
            assert "give the party's id" in out["error"]
            missing = await call(
                client, writer, "set_work_party", party="Nobody", kind="firm", **SAID
            )
            assert missing["code"] == "NOT_FOUND"


class TestRecordFields:
    async def test_sets_a_partys_trade_license_links_and_person_at_once(self) -> None:
        async with mcp_app() as client:
            auth, writer, _ = await _setup(client)
            alice = (await client.get("/api/v1/persons/", auth=auth)).json()[0]["id"]
            await call(client, writer, "set_work_party", name="Oak Fence Co",
                       kind="firm", **SAID)  # fmt: skip
            await call(client, writer, "set_work_party", name="Dana", kind="person",
                       **SAID)  # fmt: skip
            out = await call(
                client, writer, "set_work_party", party="oak fence co",
                trade="  Fencing ", license="L-1", reach_by="Dana",
                referred_by="Dana", **SAID,
            )  # fmt: skip
            party = out["party"]
            assert (party["trade"], party["license"]) == ("Fencing", "L-1")
            assert party["reach_by"]["name"] == party["referred_by"]["name"] == "Dana"
            me = await call(client, writer, "set_work_party", party="Dana",
                            person_id=alice, **SAID)  # fmt: skip
            assert me["party"]["person_id"] == alice
            cleared = await call(client, writer, "set_work_party", party="Oak Fence Co",
                                 trade="", reach_by=None, **SAID)  # fmt: skip
            assert cleared["party"]["trade"] is None
            assert cleared["party"]["reach_by"] is None
            stored = {p["name"]: p for p in (await _tracker(client, auth))["parties"]}
            assert stored["Oak Fence Co"]["license"] == "L-1"
            assert stored["Dana"]["person_id"] == alice
            history = (
                await client.get(
                    f"/api/v1/work/records/{party['id']}/history", auth=auth
                )
            ).json()
            fields = {c["field"]: c for c in history}
            assert fields["trade"]["source"] == "email 42"
            assert fields["referred_by_id"]["why"] == "Named in the quote"

    async def test_a_party_names_only_a_household_person(self) -> None:
        async with mcp_app() as client:
            _, writer, _ = await _setup(client)
            out = await call(
                client, writer, "set_work_party", name="Oak", kind="firm",
                person_id="00000000-0000-0000-0000-000000000009", **SAID,
            )  # fmt: skip
            assert out["code"] == "NOT_FOUND"

    async def test_sets_a_places_area_at_once(self) -> None:
        async with mcp_app() as client:
            auth, writer, _ = await _setup(client)
            added = await call(client, writer, "set_work_place", name="Yard",
                               area_key=" yard ", **SAID)  # fmt: skip
            assert added["place"]["area_key"] == "yard"
            cleared = await call(client, writer, "set_work_place", place="Yard",
                                 area_key="", **SAID)  # fmt: skip
            assert cleared["place"]["area_key"] is None
            stored = (await _tracker(client, auth))["places"]
            assert stored[0]["area_key"] is None


class TestPlaces:
    async def test_adds_and_changes_a_place(self) -> None:
        async with mcp_app() as client:
            auth, writer, _ = await _setup(client)
            house = await call(client, writer, "set_work_place", name="House", **SAID)
            kitchen = await call(
                client, writer, "set_work_place", name="Kitchen", part_of="House",
                **SAID,
            )  # fmt: skip
            assert kitchen["place"]["part_of"] == {
                "id": house["place"]["id"],
                "name": "House",
            }
            moved = await call(
                client, writer, "set_work_place", place="Kitchen", part_of=None,
                other_names=["Galley"], **SAID,
            )  # fmt: skip
            assert moved["place"]["part_of"] is None
            assert moved["place"]["other_names"] == ["Galley"]
            stored = {p["name"]: p for p in (await _tracker(client, auth))["places"]}
            assert stored["Kitchen"]["part_of_id"] is None
            looped = await call(
                client, writer, "set_work_place", place="House", part_of="House",
                **SAID,
            )  # fmt: skip
            assert looped["code"] == "VALIDATION_ERROR"

    async def test_a_dry_run_keeps_nothing(self) -> None:
        async with mcp_app() as client:
            auth, writer, _ = await _setup(client)
            said = {**SAID, "dry_run": True}
            dry = await call(client, writer, "set_work_place", name="Attic", **said)
            assert dry == {
                "dry_run": True,
                "added": True,
                "place": {
                    "id": None,
                    "name": "Attic",
                    "other_names": [],
                    "area_key": None,
                    "part_of": None,
                },
            }
            assert (await _tracker(client, auth))["places"] == []

    @pytest.mark.parametrize(
        ("tool", "arguments", "message"),
        [
            ("set_work_party", {"name": "X"}, "needs kind"),
            ("set_work_place", {}, "needs name"),
            ("set_work_place", {"place": "Attic"}, "at least one field"),
            ("set_work_place", {"place": "Attic", "name": None}, "cannot be null"),
            ("set_work_place", {"name": "Attic", "area_key": "a\nb"}, "area_key"),
            ("set_work_party", {"name": "X", "kind": "firm", "trade": "t\nu"}, "trade"),
            (
                "set_work_party",
                {"name": "X", "kind": "firm", "person_id": "x"},
                "person_id",
            ),
            ("set_work_party", {"name": "X", "kind": "boss"}, "kind"),
            ("set_work_place", {"name": "   "}, "name"),
            ("set_work_place", {"name": "A\nB"}, "name"),
            (
                "set_work_place",
                {"name": "A", "other_names": ["x\nKitchen"]},
                "other_names.0",
            ),
            ("set_work_place", {"name": "A", "other_names": [" "]}, "other_names.0"),
            ("set_work_place", {"place": " "}, "place"),
            ("add_work_place", {"item": "W-1"}, "place"),
        ],
    )
    async def test_a_bad_argument_is_refused(
        self, tool: str, arguments: dict[str, object], message: str
    ) -> None:
        async with mcp_app() as client:
            _, writer, _ = await _setup(client)
            out = await call(client, writer, tool, **arguments, **SAID)
            assert out.get("code") == "VALIDATION_ERROR", out
            assert message in out["error"]


class TestItemPlaces:
    async def test_puts_an_item_at_a_place_and_ends_it_there(self) -> None:
        async with mcp_app() as client:
            auth, writer, ref = await _setup(client)
            await call(
                client, writer, "set_work_place", name="Garden",
                other_names=["Yard"], **SAID,
            )  # fmt: skip
            dry = await call(
                client, writer, "add_work_place", item=ref, place="yard",
                **{**SAID, "dry_run": True},
            )  # fmt: skip
            assert dry["would_place"] is True
            assert (await call(client, writer, "get_work_item", item=ref))[
                "places"
            ] == []
            for _ in range(2):
                placed = await call(
                    client, writer, "add_work_place", item=ref, place="yard", **SAID
                )
                assert placed["placed"] is True
                assert placed["place"]["name"] == "Garden"
            item = await call(client, writer, "get_work_item", item=ref)
            assert item["places"] == ["Garden"]
            ended = await call(
                client, writer, "end_work_place", item=ref, place="Garden", **SAID
            )
            assert ended["ended"] is True
            item = await call(client, writer, "get_work_item", item=ref)
            assert item["places"] == []
            changes = [h for h in item["history"] if h["field"] == "place"]
            assert [(h["old"], h["new"]) for h in changes] == [
                ("Garden", None),
                (None, "Garden"),
            ]
            task_id = next(
                i["id"]
                for i in (await _tracker(client, auth))["items"]
                if i["title"] == "Level the base"
            )
            logged = [
                c
                for c in await _history(client, auth, task_id)
                if c["field"] == "place"
            ]
            assert {(c["actor_kind"], c["source"]) for c in logged} == {
                ("agent", "email 42")
            }

    async def test_an_unknown_place_or_item_is_not_found(self) -> None:
        async with mcp_app() as client:
            _, writer, ref = await _setup(client)
            out = await call(
                client, writer, "add_work_place", item=ref, place="Moon", **SAID
            )
            assert out["code"] == "NOT_FOUND"
            await call(client, writer, "set_work_place", name="Garden", **SAID)
            out = await call(
                client, writer, "end_work_place", item="W-999", place="Garden", **SAID
            )
            assert out["code"] == "NOT_FOUND"


TOOLS: dict[str, Callable[[str], dict[str, object]]] = {
    "set_work_party": lambda _: {"name": "Oak Fence Co", "kind": "firm"},
    "set_work_place": lambda _: {"name": "Garden"},
    "add_work_place": lambda ref: {"item": ref, "place": "Garden"},
    "end_work_place": lambda ref: {"item": ref, "place": "Garden"},
}


@pytest.mark.parametrize("tool", sorted(TOOLS))
async def test_agent_read_is_refused(tool: str) -> None:
    async with mcp_app() as client:
        persons, auth = await setup_and_login(client)
        reader = await agent_token(client, auth, persons[0]["id"], write=False)
        out = await call(client, reader, tool, **TOOLS[tool]("W-1"), **SAID)
        assert out == {
            "error": f"This token lacks the tracker:write scope for {tool}",
            "code": "FORBIDDEN",
        }


@pytest.mark.parametrize("tool", sorted(TOOLS))
async def test_a_closed_tracker_refuses(
    tool: str, set_tracker_open: Callable[[bool], None]
) -> None:
    async with mcp_app() as client:
        auth, writer, ref = await _setup(client)
        if tool == "end_work_place":
            await call(client, writer, "set_work_place", name="Garden", **SAID)
            await call(
                client, writer, "add_work_place", item=ref, place="Garden", **SAID
            )
        before = await _tracker(client, auth)
        set_tracker_open(False)
        out = await call(client, writer, tool, **TOOLS[tool](ref), **SAID)
        assert out["code"] == "TRACKER_CLOSED", out
        set_tracker_open(True)
        assert await _tracker(client, auth) == before


async def test_names_are_trimmed() -> None:
    async with mcp_app() as client:
        _, writer, _ = await _setup(client)
        await call(client, writer, "set_work_place", name="Garden", **SAID)
        out = await call(
            client, writer, "set_work_place", place=" garden ", name="  Back Yard  ",
            other_names=[" Yard "], **SAID,
        )  # fmt: skip
        assert out["place"]["name"] == "Back Yard"
        assert out["place"]["other_names"] == ["Yard"]


@pytest.mark.parametrize("use_case", [agent_set_party, agent_set_place])
async def test_adds_at_the_same_time_make_one_record(use_case: Any) -> None:
    """Each add checks the name under a lock, so only one of several at once adds."""
    async with mcp_app() as client:
        persons, _ = await setup_and_login(client)
        principal = ServicePrincipal(
            name="checker",
            role="agent-write",
            for_person_id=UUID(persons[0]["id"]),
            expires_at=datetime.now(UTC),
            expiring_soon=False,
        )
        command = AgentRecordCommand(
            WriteContext(Actor.agent(principal, None), why="w", source="s"),
            None,
            {"name": "Oak", "kind": "firm"}
            if use_case is agent_set_party
            else {"name": "Oak"},
        )
        results = await asyncio.gather(
            *(execute_use_case(use_case, command) for _ in range(3)),
            return_exceptions=True,
        )
        added = [r for r in results if not isinstance(r, BaseException)]
        refused = [r for r in results if isinstance(r, ValidationError)]
        assert (len(added), len(refused)) == (1, 2), results
