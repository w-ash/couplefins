"""v1.20.2.2: an agent merges two entries of one person or firm, and one Undo takes the
merge back."""

import asyncio
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import text

from src.application.runner import execute_use_case
from src.application.use_cases._shared.home_writes import Actor, WriteContext
from src.application.use_cases.home.agent_writes import (
    AgentMergePartyCommand,
    agent_merge_party,
)
from src.application.use_cases.home.first_view import asker
from src.application.use_cases.home.reads import read_home
from src.application.use_cases.service_tokens import ServicePrincipal
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.infrastructure.persistence.database.db_connection import get_session
from tests.integration.api._tokens import create_token
from tests.integration.conftest import login_as_bob
from tests.integration.home._home import agent_changes, read_all, read_history
from tests.integration.home.test_agent_face import mcp_app
from tests.integration.home.test_agent_phases import SAID, World, _world

DRY = {**SAID, "dry_run": True}


async def _party(w: World, name: str, kind: str = "firm", **fields: object) -> str:
    added = await w.call("set_party", name=name, kind=kind, **fields, **SAID)
    return added["party"]["id"]


async def _parties(w: World) -> dict[str, dict[str, Any]]:
    """Every stored party by name, the merged ones too."""
    return {p["name"]: p for p in (await read_all())["parties"]}


async def _update(w: World, title: str, **changes: object) -> dict[str, Any]:
    return await w.call("update_item", item=w.refs[title], changes=changes, **SAID)


async def _duplicates(w: World) -> tuple[str, str]:
    """Oak Fence Co, and its duplicate Oak Fencing, which an item is done by, one waits
    on, one has a firm due from, and a person is a member of."""
    kept = await _party(w, "Oak Fence Co", trade="Fencing")
    duplicate = await _party(
        w, "Oak Fencing", other_names=["Oak"], trade="Gates", license="L-1"
    )
    await _party(w, "Dana", "person", member_of="Oak Fencing", reach_by="Oak Fencing")
    await _update(w, "Set posts", doer_party_id=duplicate, status="done")
    await _update(w, "Hang rails", waiting_on_party_id=duplicate, asked_on="2026-12-01")
    await _update(
        w,
        "Level the base",
        firm_due="2027-03-01",
        firm_due_set_by_party_id=duplicate,
    )
    return kept, duplicate


async def _merge(w: World, **said: object) -> dict[str, Any]:
    return await w.call(
        "merge_party", party="Oak Fencing", into="Oak Fence Co", **(said or SAID)
    )


async def _undo(w: World, change_id: str, auth: Any = None) -> bool:
    response = await w.client.post(
        f"/api/v1/home/changes/{change_id}/undo", auth=auth or w.auth
    )
    assert response.status_code == 200, response.text
    return response.json()["undone"]


async def _merge_write(w: World) -> dict[str, Any]:
    """The review page's line for the merge itself."""
    return next(
        x
        for x in await agent_changes(w.alice)
        if any(c["field"] == "merged_into_id" for c in x["changes"])
    )


async def _writes_of_only(w: World, field: str) -> list[dict[str, Any]]:
    """The agent writes that changed only ``field``, newest first."""
    return [
        x
        for x in await agent_changes(w.alice)
        if [c["field"] for c in x["changes"]] == [field]
    ]


async def _a_session_waits_for_a_lock() -> None:
    """Return once a session of this database waits for a lock another holds."""
    waiting = text(
        "SELECT count(*) FROM pg_stat_activity "
        "WHERE datname = current_database() AND wait_event_type = 'Lock'"
    )
    async with asyncio.timeout(10), get_session() as session:
        while not (await session.execute(waiting)).scalar_one():
            await session.rollback()
            await asyncio.sleep(0.02)


class TestMerge:
    async def test_moves_every_link_and_retires_the_duplicate(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            kept, duplicate = await _duplicates(w)
            out = await _merge(w)

            assert out["outcome"] == "applied"
            assert out["url"].endswith(f"/home/people/{kept}")
            assert out["merged"] == {"id": duplicate, "name": "Oak Fencing"}
            assert out["party"]["other_names"] == ["Oak Fencing", "Oak"]
            assert {i["ref"]: i["fields"] for i in out["moved"]["items"]} == {
                w.refs["Set posts"]: ["doer_party_id"],
                w.refs["Hang rails"]: ["waiting_on_party_id"],
                w.refs["Level the base"]: ["firm_due_set_by_party_id"],
            }
            assert [(p["name"], p["fields"]) for p in out["moved"]["parties"]] == [
                ("Dana", ["member_of", "reach_by"])
            ]

            assert (await w.item("Set posts"))["doer_party_id"] == kept
            assert (await w.item("Set posts"))["status"] == "done"
            assert (await w.item("Hang rails"))["waiting_on_party_id"] == kept
            assert (await w.item("Level the base"))["firm_due_set_by_party_id"] == kept
            stored = await _parties(w)
            assert stored["Dana"]["member_of_id"] == stored["Dana"]["reach_by_id"]
            assert stored["Dana"]["member_of_id"] == kept
            assert stored["Oak Fencing"]["merged_into_id"] == kept

    async def test_the_kept_value_wins_and_a_blank_is_filled(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _duplicates(w)
            out = await _merge(w)
            assert (out["party"]["trade"], out["party"]["license"]) == (
                "Fencing",
                "L-1",
            )
            assert out["not_carried"] == [
                {"field": "trade", "kept": "Fencing", "dropped": "Gates"}
            ]
            assert (await _parties(w))["Oak Fencing"]["trade"] == "Gates"

    async def test_a_dry_run_shows_the_same_and_keeps_nothing(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _duplicates(w)
            before = await read_all()
            dry = await _merge(w, **DRY)
            assert dry["outcome"] == "would apply"
            assert await read_all() == before
            applied = await _merge(w)
            assert dry == {
                **{k: v for k, v in applied.items() if k not in {"url", "undo_url"}},
                "dry_run": True,
                "outcome": "would apply",
            }

    async def test_links_between_the_two_are_dropped(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _party(w, "Oak Fence Co")
            await _party(w, "Oak Fencing", reach_by="Oak Fence Co")
            await w.call(
                "set_party", party="Oak Fence Co", referred_by="Oak Fencing", **SAID
            )
            out = await _merge(w)
            assert out["party"]["referred_by"] is None
            assert out["party"]["reach_by"] is None
            assert out["not_carried"] == []

    async def test_the_household_person_moves_to_the_kept_party(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _party(w, "Oak Fence Co", "person")
            await _party(w, "Oak Fencing", "person", person_id=w.alice)
            assert (await _merge(w))["party"]["person_id"] == w.alice
            assert await _undo(w, (await _merge_write(w))["id"]) is True
            stored = await _parties(w)
            assert stored["Oak Fencing"]["person_id"] == w.alice
            assert stored["Oak Fence Co"]["person_id"] is None

    async def test_each_moved_record_logs_why_and_source(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            kept, duplicate = await _duplicates(w)
            await _merge(w)
            for record_id, field in [
                (duplicate, "merged_into_id"),
                (kept, "other_names"),
                (w.ids["Set posts"], "doer_party_id"),
            ]:
                history = await read_history(client, w.auth, record_id)
                newest = next(c for c in history if c["field"] == field)
                assert (newest["why"], newest["source"], newest["actor_kind"]) == (
                    SAID["why"],
                    SAID["source"],
                    "agent",
                )


class TestRefused:
    async def test_two_people_of_the_household(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _party(w, "Oak Fence Co", "person", person_id=w.alice)
            await _party(w, "Oak Fencing", "person", person_id=w.bob)
            before = await read_all()
            out = await _merge(w)
            assert out["code"] == "VALIDATION_ERROR"
            assert "two people of the household" in out["error"]
            assert await read_all() == before

    async def test_a_group_that_would_be_inside_itself(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _party(w, "Oak Fencing", "group")
            await _party(w, "Crew", "group", member_of="Oak Fencing")
            await _party(w, "Oak Fence Co", "group", member_of="Crew")
            before = await read_all()
            out = await _merge(w)
            assert out["code"] == "VALIDATION_ERROR"
            assert "inside itself" in out["error"]
            assert await read_all() == before

    @pytest.mark.parametrize(
        ("party", "into", "code"),
        [
            ("Oak Fence Co", "Oak Fence Co", "VALIDATION_ERROR"),
            ("Nobody", "Oak Fence Co", "NOT_FOUND"),
            ("Oak Fence Co", "Nobody", "NOT_FOUND"),
        ],
    )
    async def test_itself_or_no_such_party(
        self, party: str, into: str, code: str
    ) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _party(w, "Oak Fence Co")
            out = await w.call("merge_party", party=party, into=into, **SAID)
            assert out["code"] == code


class TestAfterwards:
    async def test_the_merged_party_takes_nothing_more(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            kept, duplicate = await _duplicates(w)
            await _merge(w)
            item = await _update(w, "Hang rails", doer_party_id=duplicate)
            assert item["code"] == "VALIDATION_ERROR"
            assert kept in item["error"]
            for path, body in [
                (f"/parties/{duplicate}", {"changes": {"trade": "x"}}),
                (f"/parties/{kept}", {"changes": {"reach_by_id": duplicate}}),
            ]:
                response = await client.patch(
                    f"/api/v1/home{path}", json={"why": "w", **body}, auth=w.auth
                )
                assert response.status_code == 422, response.text
                assert "was merged into Oak Fence Co" in response.text
            # Its name reaches the kept party.
            named = await w.call("set_party", party="Oak Fencing", license="2", **SAID)
            assert named["party"]["id"] == kept

    async def test_it_leaves_the_lists_and_keeps_its_page(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            kept, duplicate = await _duplicates(w)
            await _merge(w)

            async def get(path: str) -> dict[str, Any]:
                response = await client.get(f"/api/v1/home/{path}", auth=w.auth)
                assert response.status_code == 200, response.text
                return response.json()

            assert duplicate not in str(await get("parties"))
            choices = {p["value"] for p in (await get("pickers"))["parties"]}
            assert kept in choices
            assert duplicate not in choices
            page = await get(f"parties/{duplicate}")
            assert page["actions"] == []
            assert page["fields"][0]["label"] == "Merged into"
            assert page["fields"][0]["cell"]["text"] == "Oak Fence Co"
            _, sync = await create_token(
                client, w.auth, name="sync", role="sync", expires="365d"
            )
            export = (await client.get("/api/ext/v1/home/export", auth=sync)).json()
            assert kept in {p["id"] for p in export["parties"]}
            assert duplicate not in {p["id"] for p in export["parties"]}
            history = str(await get(f"records/{duplicate}/history"))
            assert "Merged into Oak Fence Co" in history
            history = str(await get(f"records/{w.ids['Hang rails']}/history"))
            assert "Now waits on Oak Fence Co (was Oak Fencing)" in history

    async def test_a_retired_id_answers_with_the_kept_one(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            kept, duplicate = await _duplicates(w)
            await _merge(w)
            for tool, arguments in [
                ("set_party", {"party": duplicate, "trade": "x"}),
                ("set_party", {"party": "Dana", "member_of": duplicate}),
                ("merge_party", {"party": duplicate, "into": "Dana"}),
                ("merge_party", {"party": "Dana", "into": duplicate}),
            ]:
                out = await w.call(tool, **arguments, **SAID)
                assert out["code"] == "VALIDATION_ERROR", out
                assert kept in out["error"]

    async def test_a_merge_and_its_undo_are_no_news_and_no_new_ask(self) -> None:
        """Bob changed only who the task waits on, so he is the one who asked."""
        async with mcp_app() as client:
            w = await _world(client)
            _, duplicate = await _duplicates(w)
            pine = await _party(w, "Pine Ltd")
            await _update(w, "Hang rails", waiting_on_party_id=pine)
            bob = await login_as_bob(client)
            response = await client.patch(
                f"/api/v1/home/items/{w.ids['Hang rails']}",
                json={"why": "asked", "changes": {"waiting_on_party_id": duplicate}},
                auth=bob,
            )
            assert response.status_code == 200, response.text

            async def news() -> tuple[str, datetime]:
                read = await execute_use_case(read_home)
                item = read.items[UUID(w.ids["Hang rails"])]
                return str(asker(read, item)), read.home.last_changed[item.id]

            before = await news()
            assert before[0] == w.bob
            await _merge(w)
            assert await news() == before
            assert await _undo(w, (await _merge_write(w))["id"]) is True
            assert await news() == before

    async def test_writes_at_the_same_time_never_name_the_retired_one(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            kept, duplicate = await _duplicates(w)
            titles = ("Set posts", "Hang rails", "Level the base")
            await asyncio.gather(
                *(_update(w, t, doer_party_id=duplicate) for t in titles),
                _merge(w),
                *(_update(w, t, doer_party_id=duplicate) for t in titles),
            )
            assert (await _parties(w))["Oak Fencing"]["merged_into_id"] == kept
            named = {i["doer_party_id"] for i in (await read_all())["items"]}
            assert duplicate not in named

    async def test_a_choice_at_the_same_time_never_names_the_retired_one(self) -> None:
        """The merge commits while the choice waits for a row the merge's transaction
        holds, so a choice that had read its items already would save them stale."""
        async with mcp_app() as client:
            w = await _world(client)
            kept, duplicate = await _duplicates(w)
            await w.add("Which wood", "decision", "Fence")
            await w.add("Cedar", "option", "Which wood")
            await w.add("Pine", "option", "Which wood")
            await w.add("Buy pine", "task", "Pine")
            await _update(w, "Buy pine", doer_party_id=duplicate)
            principal = ServicePrincipal(
                name="checker",
                role="agent-write",
                for_person_id=UUID(w.alice),
                expires_at=datetime.now(UTC),
                expiring_soon=False,
            )
            ctx = WriteContext(Actor.agent(principal, None), why="w", source="s")
            choice = w.call(
                "choose_option",
                decision=w.refs["Which wood"],
                options=[w.refs["Cedar"]],
                **SAID,
            )

            async def merge_meanwhile(
                uow: UnitOfWorkProtocol,
            ) -> asyncio.Task[dict[str, Any]]:
                await uow.parties.lock_names()
                await uow.items.get_for_update(UUID(w.ids["Cedar"]))
                choosing = asyncio.create_task(choice)
                await _a_session_waits_for_a_lock()
                await agent_merge_party(
                    uow, ctx, AgentMergePartyCommand("Oak Fencing", "Oak Fence Co")
                )
                return choosing

            chosen = await (await execute_use_case(merge_meanwhile))
            assert chosen["outcome"] == "applied", chosen
            item = await w.item("Buy pine")
            assert (item["status"], item["doer_party_id"]) == ("dropped", kept)


class TestUndo:
    @pytest.mark.parametrize("part", ["merged_into_id", "doer_party_id", "other_names"])
    async def test_undo_from_any_part_takes_the_whole_merge_back(
        self, part: str
    ) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _duplicates(w)
            before = await read_all()
            await _merge(w)
            write = next(
                x
                for x in await agent_changes(w.alice)
                if any(c["field"] == part for c in x["changes"])
            )
            bob = await login_as_bob(client)
            assert await _undo(w, write["id"], bob) is True
            assert await read_all() == before
            # The merge can be made again.
            assert (await _merge(w))["outcome"] == "applied"

    async def test_nothing_is_undone_when_something_moved_since(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _duplicates(w)
            await _merge(w)
            await _update(w, "Set posts", doer_party_id=await _party(w, "Pine Ltd"))
            before = await read_all()
            assert await _undo(w, (await _merge_write(w))["id"]) is False
            assert await read_all() == before

    async def test_nothing_is_undone_when_the_kept_party_merged_on(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _party(w, "Oak Fence Co")
            await _party(w, "Oak Fencing")
            await _party(w, "Oak Group")
            await _merge(w)
            first = (await _merge_write(w))["id"]
            await w.call("merge_party", party="Oak Fence Co", into="Oak Group", **SAID)
            assert await _undo(w, first) is False
            stored = await _parties(w)
            assert stored["Oak Group"]["other_names"] == ["Oak Fence Co", "Oak Fencing"]

    async def test_an_older_write_undoes_to_the_kept_party(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            kept, _ = await _duplicates(w)
            await _update(w, "Set posts", doer_party_id=await _party(w, "Pine Ltd"))
            older = (await _writes_of_only(w, "doer_party_id"))[0]
            await _merge(w)
            assert await _undo(w, older["id"]) is True
            assert (await w.item("Set posts"))["doer_party_id"] == kept

    async def test_an_older_write_to_the_merged_party_is_not_undone(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _duplicates(w)
            await w.call("set_party", party="Oak Fencing", trade="Posts", **SAID)
            await _merge(w)
            older = (await _writes_of_only(w, "trade"))[0]
            assert [m["field"] for m in older["moved"]] == ["merged_into_id"]
            assert await _undo(w, older["id"]) is False

    @pytest.mark.parametrize("link", ["reach_by", "member_of"])
    async def test_an_older_link_to_the_duplicate_undoes_to_none(
        self, link: str
    ) -> None:
        """The party that stands for the duplicate now is the one the link is on."""
        async with mcp_app() as client:
            w = await _world(client)
            await _party(w, "Oak Fencing")
            await _party(w, "Dana", "person")
            await _party(w, "Oak Fence Co", **{link: "Oak Fencing"})
            await w.call("set_party", party="Oak Fence Co", **{link: "Dana"}, **SAID)
            older = (await _writes_of_only(w, f"{link}_id"))[0]
            await _merge(w)
            assert await _undo(w, older["id"]) is True
            assert (await _parties(w))["Oak Fence Co"][f"{link}_id"] is None

    async def test_an_item_with_a_stale_fallback_still_moves(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            kept, duplicate = await _duplicates(w)
            await w.add("Which wood", "decision", "Fence")
            await w.add("Which stain", "decision", "Fence")
            await w.add("Cedar", "option", "Which wood")
            await _update(
                w,
                "Which wood",
                firm_due="2027-03-01",
                firm_due_set_by_party_id=duplicate,
                fallback_option_id=w.ids["Cedar"],
            )
            moved = await w.call(
                "move_item",
                item=w.refs["Cedar"],
                type="option",
                parent=w.refs["Which stain"],
                **SAID,
            )
            assert moved["outcome"] == "applied", moved
            assert (await _merge(w))["outcome"] == "applied"
            assert (await w.item("Which wood"))["firm_due_set_by_party_id"] == kept
            assert await _undo(w, (await _merge_write(w))["id"]) is True
            assert (await w.item("Which wood"))["firm_due_set_by_party_id"] == duplicate

    async def test_two_undos_at_once_undo_once(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _duplicates(w)
            before = await read_all()
            await _merge(w)
            path = f"/api/v1/home/changes/{(await _merge_write(w))['id']}/undo"
            bob = await login_as_bob(client)
            replies = await asyncio.gather(
                *(client.post(path, auth=auth) for auth in (w.auth, bob))
            )
            assert sorted(r.status_code for r in replies) == [200, 422]
            assert await read_all() == before
