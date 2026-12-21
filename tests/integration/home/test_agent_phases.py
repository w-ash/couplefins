"""v1.19.0: phases, a project's phase and priority, an item's position, moves, and the
batch that applies them all at once or not at all."""

from collections.abc import Callable
import json
from typing import Any

from httpx import AsyncClient
import pytest

from tests.integration.api._tokens import Bearer, create_token
from tests.integration.conftest import CookieAuth, setup_and_login
from tests.integration.home._home import agent_changes, read_all, read_history
from tests.integration.home.test_agent_face import agent_token, call, mcp_app

SAID = {
    "why": "Putting the work in order",
    "source": "Alice, in chat, 12 December 2026",
    "dry_run": False,
}


class World:
    """Alice's writer token, and items by title: Fence (Set posts, Hang rails), Shed
    (Level the base), and Gate, an empty project; Alice owns the projects."""

    def __init__(
        self,
        client: AsyncClient,
        auth: CookieAuth,
        writer: Bearer,
        alice: str,
        bob: str,
    ) -> None:
        self.client = client
        self.alice = alice
        self.bob = bob
        self.auth = auth
        self.writer = writer
        self.refs: dict[str, str] = {}
        self.ids: dict[str, str] = {}

    async def call(self, tool: str, **arguments: object) -> dict[str, Any]:
        return await call(self.client, self.writer, tool, **arguments)

    async def item(self, title: str) -> dict[str, Any]:
        whole = await read_all()
        return next(i for i in whole["items"] if i["id"] == self.ids[title])

    async def read(self, title: str) -> dict[str, Any]:
        return await self.call("get_item", item=self.refs[title])

    async def review(self) -> dict[str, Any]:
        """Alice's review page, every agent change on it."""
        response = await self.client.get(
            "/api/v1/home/review", params={"view": "all"}, auth=self.auth
        )
        assert response.status_code == 200, response.text
        return response.json()

    async def place(self, title: str, position: int | None) -> dict[str, Any]:
        return await self.call(
            "update_item",
            item=self.refs[title],
            changes={"position": position},
            **SAID,
        )

    async def positions(self, *titles: str) -> list[int | None]:
        return [(await self.item(t))["position"] for t in titles]

    async def phases(self) -> list[dict[str, Any]]:
        return (await self.call("list_phases"))["phases"]

    async def add(
        self, title: str, kind: str, parent: str | None = None, owner: str | None = None
    ) -> None:
        """Add an item as Alice; a project or decision is owned by ``owner``, else
        Alice."""
        body: dict[str, object] = {"type": kind, "title": title, "why": "plan"}
        if parent:
            body["parent_id"] = self.ids[parent]
        if kind in {"project", "decision"}:
            body["fields"] = {"owner_person_id": owner or self.alice}
        made = await self.client.post("/api/v1/home/items", json=body, auth=self.auth)
        assert made.status_code == 201, made.text
        self.ids[title] = made.json()["id"]
        found = await self.call("search_items", query=title)
        self.refs[title] = next(i["ref"] for i in found["items"] if i["title"] == title)

    async def undo_last(self, title: str) -> bool:
        """Undo, as Alice on the review page, the newest agent write to the item."""
        writes = await agent_changes(self.alice)
        write = next(
            w for w in writes if w["changes"][0]["record_id"] == self.ids[title]
        )
        response = await self.client.post(
            f"/api/v1/home/changes/{write['changes'][0]['id']}/undo", auth=self.auth
        )
        assert response.status_code == 200, response.text
        return response.json()["undone"]


async def _world(client: AsyncClient) -> World:
    persons, auth = await setup_and_login(client)
    alice = persons[0]["id"]
    writer = await agent_token(client, auth, alice, write=True)
    world = World(client, auth, writer, alice, persons[1]["id"])
    for title, kind, parent in [
        ("Fence", "project", None),
        ("Set posts", "task", "Fence"),
        ("Hang rails", "task", "Fence"),
        ("Shed", "project", None),
        ("Level the base", "task", "Shed"),
        ("Gate", "project", None),
    ]:
        await world.add(title, kind, parent)
    return world


class TestPhases:
    async def test_adds_lists_and_changes_phases(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            b = await w.call("set_phase", name="Phase B", position=2, **SAID)
            a = await w.call(
                "set_phase",
                name="Phase A",
                position=1,
                starts_on="2027-03-01",
                ends_on="2027-05-31",
                **SAID,
            )
            assert a["added"] is True
            assert (a["phase"]["starts_on"], a["phase"]["ends_on"]) == (
                "2027-03-01",
                "2027-05-31",
            )
            assert [p["name"] for p in await w.phases()] == ["Phase A", "Phase B"]
            moved = await w.call(
                "set_phase",
                phase="phase b",
                position=0,
                ends_on="2027-02-28",
                **SAID,
            )
            assert moved["added"] is False
            assert moved["phase"] == {
                "id": b["phase"]["id"],
                "name": "Phase B",
                "position": 0,
                "starts_on": None,
                "ends_on": "2027-02-28",
            }
            cleared = await w.call("set_phase", phase="Phase A", starts_on=None, **SAID)
            assert cleared["phase"]["starts_on"] is None
            assert cleared["phase"]["ends_on"] == "2027-05-31"
            backwards = await w.call(
                "set_phase", phase="Phase A", starts_on="2027-06-01", **SAID
            )
            assert backwards["code"] == "VALIDATION_ERROR"
            assert "ends on or after" in backwards["error"]
            assert [p["name"] for p in await w.phases()] == ["Phase B", "Phase A"]
            again = await w.call("set_phase", name="PHASE A", position=5, **SAID)
            assert again["code"] == "VALIDATION_ERROR"
            assert a["phase"]["id"] in again["error"]

    async def test_a_dry_run_keeps_nothing(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            dry = await w.call(
                "set_phase",
                name="Phase A",
                position=1,
                **{**SAID, "dry_run": True},
            )
            assert dry["phase"]["id"] is None
            assert await w.phases() == []

    @pytest.mark.parametrize(
        ("arguments", "message"),
        [
            ({"name": "Phase A"}, "needs name and position"),
            ({"phase": "Phase A"}, "at least one field"),
            ({"name": "Phase A", "position": -1}, "position"),
            ({"name": "Phase A", "position": 1, "other_names": []}, "other_names"),
        ],
    )
    async def test_a_bad_argument_is_refused(
        self, arguments: dict[str, object], message: str
    ) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            out = await w.call("set_phase", **arguments, **SAID)
            assert out.get("code") == "VALIDATION_ERROR", out
            assert message in out["error"]


class TestOrderFields:
    async def test_phase_priority_and_position_apply_at_once(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            phase = (await w.call("set_phase", name="Phase A", position=1, **SAID))[
                "phase"
            ]
            out = await w.call(
                "update_item",
                item=w.refs["Fence"],
                changes={"phase_id": phase["id"], "priority": "must"},
                **SAID,
            )
            assert {f["outcome"] for f in out["fields"]} == {"applied"}
            assert [f["field"] for f in out["fields"]] == [
                "phase_id",
                "priority",
                "position",
            ]
            fence = await w.read("Fence")
            assert (fence["phase"], fence["priority"], fence["position"]) == (
                "Phase A",
                "must",
                0,
            )
            assert await w.positions("Shed", "Gate") == [0, 1]

    async def test_position_inserts_and_renumbers(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            out = await w.place("Gate", 0)
            assert out["fields"] == [
                {"field": "position", "outcome": "applied", "old": "2", "new": "0"}
            ]
            assert await w.positions("Gate", "Fence", "Shed") == [0, 1, 2]
            await w.place("Hang rails", 0)
            assert await w.positions("Hang rails", "Set posts") == [0, 1]
            history = await read_history(client, w.auth, w.ids["Set posts"])
            assert [c["new_value"] for c in history if c["field"] == "position"] == [
                "0"
            ], "a shift is no change"

    async def test_position_past_the_end_lands_last(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            out = await w.place("Fence", 9)
            assert out["fields"][0]["new"] == "2"
            assert await w.positions("Shed", "Gate", "Fence") == [0, 1, 2]

    async def test_null_position_puts_last(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            out = await w.place("Set posts", None)
            assert out["fields"][0]["new"] == "1"
            assert await w.positions("Hang rails", "Set posts") == [0, 1]
            added = await w.call(
                "add_item", type="task", title="Dig", parent=w.refs["Fence"],
                fields={"position": 0}, **SAID,
            )  # fmt: skip
            assert (await w.call("get_item", item=added["ref"]))["position"] == 0
            assert await w.positions("Hang rails", "Set posts") == [1, 2]

    @pytest.mark.parametrize(
        ("title", "changes", "message"),
        [
            ("Set posts", {"priority": "must"}, "Only a project has a phase"),
            ("Set posts", {"position": -1}, "changes.position"),
            ("Fence", {"priority": "maybe"}, "changes.priority"),
        ],
    )
    async def test_a_field_on_the_wrong_item_is_refused(
        self, title: str, changes: dict[str, object], message: str
    ) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            out = await w.call(
                "update_item", item=w.refs[title], changes=changes, **SAID
            )
            assert out.get("code") == "VALIDATION_ERROR", out
            assert message in out["error"]


class TestMoves:
    async def test_a_step_moves_to_another_project_and_undoes(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            moved = await w.call(
                "move_item",
                item=w.refs["Set posts"],
                type="task",
                parent=w.refs["Shed"],
                **SAID,
            )
            assert moved == {
                "dry_run": False,
                "outcome": "applied",
                "ref": w.refs["Set posts"],
                "type": "task",
                "status": "open",
                "parent": w.refs["Shed"],
                "was": {"type": "task", "parent": w.refs["Fence"]},
                "cleared": {},
                "url": f"/home/tasks/{w.ids['Set posts']}",
                "undo_url": "/home/review",
            }
            assert (await w.item("Set posts"))["parent_id"] == w.ids["Shed"]
            assert await w.positions("Level the base", "Set posts") == [0, 1]
            assert await w.positions("Hang rails") == [0]
            assert await w.undo_last("Set posts") is True
            assert (await w.item("Set posts"))["parent_id"] == w.ids["Fence"]
            assert await w.positions("Set posts", "Hang rails") == [0, 1]

    async def test_a_project_becomes_a_step_and_undoes(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            phase = (await w.call("set_phase", name="Phase A", position=1, **SAID))[
                "phase"
            ]
            await w.call(
                "update_item",
                item=w.refs["Gate"],
                changes={"phase_id": phase["id"], "priority": "could"},
                **SAID,
            )
            gate = await w.item("Gate")
            moved = await w.call(
                "move_item",
                item=w.refs["Gate"],
                type="task",
                parent=w.refs["Fence"],
                **SAID,
            )
            assert moved["was"] == {"type": "project", "parent": None}
            assert moved["cleared"] == {
                "owner_person_id": gate["owner_person_id"],
                "phase_id": phase["id"],
                "priority": "could",
            }
            step = await w.item("Gate")
            assert (step["type"], step["owner_person_id"]) == ("task", None)
            assert (await w.read("Gate"))["priority"] is None
            history = await read_history(client, w.auth, w.ids["Gate"])
            cleared = {c["field"] for c in history if c["new_value"] is None}
            assert {"owner_person_id", "phase_id", "priority"} <= cleared
            assert await w.undo_last("Gate") is True
            back = await w.item("Gate")
            assert (back["type"], back["parent_id"], back["owner_person_id"]) == (
                "project",
                None,
                gate["owner_person_id"],
            )
            read = await w.read("Gate")
            assert (read["phase"], read["priority"]) == ("Phase A", "could")

    async def test_an_open_step_made_a_project_keeps_its_owner_and_status(
        self,
    ) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            out = await w.call(
                "move_item", item=w.refs["Hang rails"], type="project", **SAID
            )
            assert (out["type"], out["status"], out["parent"]) == (
                "project",
                "open",
                None,
            )
            made = await w.item("Hang rails")
            assert made["owner_person_id"] == w.alice
            assert await w.undo_last("Hang rails") is True
            back = await w.item("Hang rails")
            assert (back["type"], back["status"], back["owner_person_id"]) == (
                "task",
                "open",
                None,
            )

    async def test_open_work_made_an_option_stays_open(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            decision = await w.call(
                "add_item",
                type="decision",
                title="Which wood",
                parent=w.refs["Fence"],
                **SAID,
            )
            out = await w.call(
                "move_item",
                item=w.refs["Set posts"],
                type="option",
                parent=decision["ref"],
                **SAID,
            )
            assert (out["type"], out["status"]) == ("option", "open")

    async def test_a_decision_made_a_task_lists_its_pick_as_cleared(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            for title in ("Stain", "Paint"):
                await w.add(title, "decision", "Shed")
            moved = await w.call(
                "move_item", item=w.refs["Stain"], type="task",
                parent=w.refs["Shed"], **SAID,
            )  # fmt: skip
            assert moved["cleared"] == {"pick": "one", "owner_person_id": w.alice}
            batch = await w.call(
                "apply_batch",
                changes=[{"kind": "move_item", "item": w.refs["Paint"],
                          "type": "task", "parent": w.refs["Shed"]}],
                **SAID,
            )  # fmt: skip
            assert batch["changes"][0]["cleared"] == moved["cleared"]

    async def test_a_done_item_never_becomes_a_decision(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.call(
                "update_item",
                item=w.refs["Set posts"],
                changes={"status": "done"},
                **SAID,
            )
            out = await w.call(
                "move_item",
                item=w.refs["Set posts"],
                type="decision",
                parent=w.refs["Fence"],
                **SAID,
            )
            assert out.get("code") == "VALIDATION_ERROR", out
            assert "never done" in out["error"]

    async def test_undoing_an_older_move_gives_back_the_place_it_had(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.call(
                "move_item",
                item=w.refs["Hang rails"],
                type="task",
                parent=w.refs["Shed"],
                **SAID,
            )
            await w.place("Hang rails", 0)
            assert await w.positions("Hang rails", "Level the base") == [0, 1]
            writes = await agent_changes(w.alice)
            move = next(
                x
                for x in writes
                if x["changes"][0]["record_id"] == w.ids["Hang rails"]
                and any(c["field"] == "parent_id" for c in x["changes"])
            )
            undone = await client.post(
                f"/api/v1/home/changes/{move['changes'][0]['id']}/undo", auth=w.auth
            )
            assert undone.json()["undone"] is True
            assert (await w.item("Hang rails"))["parent_id"] == w.ids["Fence"]
            assert await w.positions("Set posts", "Hang rails") == [0, 1]
            assert await w.positions("Level the base") == [0]

    @pytest.mark.parametrize(
        ("tool", "arguments", "path"),
        [
            ("update_item", {"item": "Set posts", "changes": {"position": 2**31}},
             "changes.position"),
            ("set_phase", {"name": "Phase A", "position": 2**31}, "position"),
            ("apply_batch", {"changes": [{"kind": "update_item",
              "item": "Set posts", "position": 2**31}]}, "changes.0"),
        ],
    )  # fmt: skip
    async def test_a_position_past_the_largest_is_refused(
        self, tool: str, arguments: dict[str, Any], path: str
    ) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            if "item" in arguments:
                arguments = {**arguments, "item": w.refs[arguments["item"]]}
            if tool == "apply_batch":
                arguments = {
                    "changes": [
                        {**arguments["changes"][0], "item": w.refs["Set posts"]}
                    ]
                }
            out = await w.call(tool, **arguments, **SAID)
            assert out.get("code") == "VALIDATION_ERROR", out
            assert path in out["error"]


class TestBatch:
    async def test_the_event_names_every_kind_and_record_it_touched(self) -> None:
        from src.infrastructure.events.event_bus import event_bus

        queue = event_bus.subscribe()
        try:
            async with mcp_app() as client:
                w = await _world(client)
                while not queue.empty():
                    queue.get_nowait()
                await w.call(
                    "apply_batch",
                    changes=[
                        {"kind": "set_phase", "name": "Phase A", "position": 1},
                        {"kind": "update_item", "item": w.refs["Fence"],
                         "phase": "Phase A"},
                    ],
                    **SAID,
                )  # fmt: skip
                [event] = [json.loads(queue.get_nowait()) for _ in range(queue.qsize())]
                assert event["entity"] == "home"
                assert event["kinds"] == ["phase", "item"]
                assert len(event["ids"]) == 2

                await w.call(
                    "update_item", item=w.refs["Fence"], changes={"priority": "must"},
                    **{**SAID, "dry_run": True},
                )  # fmt: skip
                assert queue.empty()
        finally:
            event_bus.unsubscribe(queue)

    async def test_applies_every_change_at_once(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            out = await w.call(
                "apply_batch",
                changes=[
                    {"kind": "set_phase", "name": "Phase A", "position": 1},
                    {
                        "kind": "update_item",
                        "item": w.refs["Fence"],
                        "phase": "phase a",
                        "priority": "must",
                    },
                    {"kind": "update_item", "item": w.refs["Hang rails"],
                     "position": 0},
                    {"kind": "move_item", "item": w.refs["Level the base"],
                     "type": "task", "parent": w.refs["Fence"]},
                ],
                agent_label="ordering",
                **SAID,
            )  # fmt: skip
            assert out["count"] == 4
            assert [c["kind"] for c in out["changes"]] == [
                "set_phase",
                "update_item",
                "update_item",
                "move_item",
            ]
            assert {c["outcome"] for c in out["changes"]} == {"applied"}
            fence = await w.read("Fence")
            assert (fence["phase"], fence["priority"]) == ("Phase A", "must")
            assert (await w.read("Hang rails"))["position"] == 0
            assert (await w.item("Level the base"))["parent_id"] == w.ids["Fence"]
            history = await read_history(client, w.auth, w.ids["Fence"])
            assert {(c["agent_label"], c["source"]) for c in history[:2]} == {
                ("ordering", SAID["source"])
            }

    async def test_a_dry_run_reports_each_change_and_keeps_nothing(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            out = await w.call(
                "apply_batch",
                changes=[
                    {"kind": "set_phase", "name": "Phase A", "position": 1},
                    {"kind": "update_item", "item": w.refs["Fence"],
                     "phase": "Phase A"},
                ],
                **{**SAID, "dry_run": True},
            )  # fmt: skip
            assert [c["outcome"] for c in out["changes"]] == ["would apply"] * 2
            assert out["changes"][0]["phase"]["id"] is None
            assert out["changes"][1]["fields"] == [
                {"field": "phase_id", "old": None, "new": None},
                {"field": "position", "old": "0", "new": "0"},
            ]
            assert await w.phases() == []
            assert (await w.read("Fence"))["phase"] is None

    @pytest.mark.parametrize(
        ("failing", "code"),
        [
            ({"kind": "update_item", "item": "W-999", "position": 1}, "NOT_FOUND"),
            (
                {"kind": "update_item", "item": "Set posts", "priority": "must"},
                "VALIDATION_ERROR",
            ),
            (
                {
                    "kind": "move_item",
                    "item": "Hang rails",
                    "type": "option",
                    "parent": "Set posts",
                },
                "VALIDATION_ERROR",
            ),
            (
                {"kind": "set_phase", "name": "Phase A", "position": 9},
                "VALIDATION_ERROR",
            ),
        ],
    )
    async def test_one_refusal_keeps_nothing(
        self, failing: dict[str, object], code: str
    ) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            failing = {
                k: w.refs.get(str(v), v) if k in {"item", "parent"} else v
                for k, v in failing.items()
            }
            out = await w.call(
                "apply_batch",
                changes=[
                    {"kind": "set_phase", "name": "Phase A", "position": 1},
                    {"kind": "update_item", "item": w.refs["Fence"],
                     "priority": "must"},
                    {"kind": "move_item", "item": w.refs["Level the base"],
                     "type": "task", "parent": w.refs["Fence"]},
                    failing,
                ],
                **SAID,
            )  # fmt: skip
            assert out.get("code") == code, out
            assert out["error"].startswith("changes.3: ")
            assert await w.phases() == []
            assert (await w.read("Fence"))["priority"] is None
            assert (await w.item("Level the base"))["parent_id"] == w.ids["Shed"]

    @pytest.mark.parametrize(
        ("change", "message"),
        [
            ({"kind": "set_item_date", "item": "W-1", "kind_": "start"}, "kind"),
            ({"kind": "add_blocker", "item": "W-1", "blocker": "W-2"}, "kind"),
            ({"kind": "update_item", "item": "W-1", "title": "New"}, "title"),
            ({"kind": "update_item", "item": "W-1", "status": "done"}, "status"),
            ({"kind": "update_item", "item": "W-1", "owner_person_id": None},
             "owner_person_id"),
            ({"kind": "update_item", "item": "W-1"}, "phase, priority, or position"),
            ({"kind": "move_item", "item": "W-1"}, "type"),
        ],
    )  # fmt: skip
    async def test_only_its_own_kinds_and_fields_are_taken(
        self, change: dict[str, object], message: str
    ) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            before = await w.item("Fence")
            out = await w.call(
                "apply_batch",
                changes=[
                    {"kind": "update_item", "item": w.refs["Fence"],
                     "priority": "must"},
                    change,
                ],
                **SAID,
            )  # fmt: skip
            assert out.get("code") == "VALIDATION_ERROR", out
            assert message in out["error"]
            assert await w.item("Fence") == before

    async def test_an_empty_batch_is_refused(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            out = await w.call("apply_batch", changes=[], **SAID)
            assert out.get("code") == "VALIDATION_ERROR", out

    async def test_each_items_part_undoes_on_the_review_page(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.call(
                "apply_batch",
                changes=[
                    {"kind": "update_item", "item": w.refs["Fence"],
                     "priority": "must"},
                    {"kind": "move_item", "item": w.refs["Level the base"],
                     "type": "task", "parent": w.refs["Fence"]},
                ],
                **SAID,
            )  # fmt: skip
            assert await w.undo_last("Level the base") is True
            assert (await w.item("Level the base"))["parent_id"] == w.ids["Shed"]
            assert (await w.read("Fence"))["priority"] == "must"
            assert await w.undo_last("Fence") is True
            assert (await w.read("Fence"))["priority"] is None

    async def test_batch_positions_in_order_give_that_order(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            for title in ("Dig", "Paint"):
                await w.add(title, "task", "Fence")
            sent = ["Paint", "Hang rails", "Set posts", "Dig"]
            out = await w.call(
                "apply_batch",
                changes=[
                    {"kind": "update_item", "item": w.refs[title], "position": n}
                    for n, title in enumerate(sent)
                ],
                **SAID,
            )
            assert out["count"] == 4
            assert await w.positions(*sent) == [0, 1, 2, 3]


class TestReads:
    async def test_search_items_lists_in_home_order(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.call(
                "apply_batch",
                changes=[
                    {"kind": "set_phase", "name": "Later", "position": 2},
                    {"kind": "set_phase", "name": "Soon", "position": 1},
                    {"kind": "update_item", "item": w.refs["Fence"], "phase": "Later"},
                    {"kind": "update_item", "item": w.refs["Gate"], "phase": "Later",
                     "priority": "could"},
                    {"kind": "update_item", "item": w.refs["Hang rails"],
                     "position": 0},
                ],
                **SAID,
            )  # fmt: skip
            found = await w.call("search_items")
            assert [i["title"] for i in found["items"]] == [
                "Gate",
                "Fence",
                "Hang rails",
                "Set posts",
                "Shed",
                "Level the base",
            ]

    async def test_under_lists_in_position_order(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.place("Hang rails", 0)
            under = (await w.read("Fence"))["under"]
            assert [u.split(" ", 1)[1] for u in under] == [
                "Hang rails (ready)",
                "Set posts (ready)",
            ]

    async def test_the_export_shows_phases_and_order_fields(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.call(
                "apply_batch",
                changes=[
                    {"kind": "set_phase", "name": "Phase A", "position": 1,
                     "starts_on": "2027-03-01", "ends_on": "2027-04-30"},
                    {"kind": "update_item", "item": w.refs["Fence"],
                     "phase": "Phase A", "priority": "should"},
                    {"kind": "update_item", "item": w.refs["Set posts"],
                     "position": 1},
                ],
                **SAID,
            )  # fmt: skip
            _, sync = await create_token(client, w.auth, name="sync", role="sync")
            export = (await client.get("/api/ext/v1/home/export", auth=sync)).json()
            phase = export["phases"][0]
            assert {
                k: phase[k] for k in ("name", "position", "starts_on", "ends_on")
            } == {
                "name": "Phase A",
                "position": 1,
                "starts_on": "2027-03-01",
                "ends_on": "2027-04-30",
            }
            items = {i["title"]: i for i in export["items"]}
            assert items["Fence"]["phase"] == {"id": phase["id"], "name": "Phase A"}
            assert items["Fence"]["priority"] == "should"
            assert items["Set posts"]["position"] == 1
            assert items["Shed"]["phase"] is None
            found = await w.call("search_items", query="Fence")
            assert found["items"][0]["phase"] == "Phase A"


WRITES: dict[str, Callable[[World], dict[str, object]]] = {
    "set_phase": lambda _: {"name": "Phase A", "position": 1},
    "move_item": lambda w: {
        "item": w.refs["Set posts"],
        "type": "task",
        "parent": w.refs["Shed"],
    },
    "apply_batch": lambda w: {
        "changes": [
            {"kind": "update_item", "item": w.refs["Fence"], "priority": "must"}
        ]
    },
    "undo_batch": lambda _: {"batch": "00000000-0000-4000-8000-000000000000"},
}


@pytest.mark.parametrize("tool", sorted(WRITES))
async def test_agent_read_reads_phases_but_writes_nothing(tool: str) -> None:
    async with mcp_app() as client:
        w = await _world(client)
        reader = await agent_token(client, w.auth, w.alice, write=False, name="reader")
        assert (await call(client, reader, "list_phases")) == {"phases": []}
        out = await call(client, reader, tool, **WRITES[tool](w), **SAID)
        assert out == {
            "error": f"This token lacks the home:write scope for {tool}",
            "code": "FORBIDDEN",
        }


async def test_undo_restores_a_field_a_batch_changed_twice() -> None:
    """A batch that sets a step's position, then moves it, which sets it again: the undo
    gives back the position from before the batch."""
    async with mcp_app() as client:
        w = await _world(client)
        await w.call(
            "apply_batch",
            changes=[
                {"kind": "update_item", "item": w.refs["Set posts"], "position": 1},
                {"kind": "move_item", "item": w.refs["Set posts"], "type": "task",
                 "parent": w.refs["Shed"]},
            ],
            **SAID,
        )  # fmt: skip
        assert await w.positions("Level the base", "Set posts") == [0, 1]
        assert await w.undo_last("Set posts") is True
        assert (await w.item("Set posts"))["parent_id"] == w.ids["Fence"]
        assert await w.positions("Set posts", "Hang rails") == [0, 1]
