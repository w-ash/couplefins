"""v1.19.0: what the reworking agent needs beyond phases. Moves and merges apply at once
on any item, whoever owns it, and the owner before the write undoes them; merges in the
batch and their undo; notes apply at once."""

from typing import Any

from httpx import AsyncClient
import pytest

from tests.integration.api._tokens import Bearer
from tests.integration.conftest import CookieAuth, login_as_bob
from tests.integration.work.test_agent_face import (
    _capture,
    agent_token,
    call,
    mcp_app,
)
from tests.integration.work.test_agent_phases import SAID, World, _world


async def _update(
    client: AsyncClient, writer: Bearer, ref: str, **changes: object
) -> dict[str, Any]:
    return await call(
        client, writer, "update_work_item", item=ref, changes=changes, **SAID
    )


async def _writes(client: AsyncClient, auth: CookieAuth) -> list[dict[str, Any]]:
    return (await client.get("/api/v1/work/agent-changes", auth=auth)).json()


async def _undo_write(client: AsyncClient, auth: CookieAuth, record_id: str) -> bool:
    """Undo, as the reader, the agent's newest write to the item."""
    write = next(
        x
        for x in await _writes(client, auth)
        if x["changes"][0]["record_id"] == record_id
    )
    response = await client.post(f"/api/v1/work/changes/{write['id']}/undo", auth=auth)
    assert response.status_code == 200, response.text
    return response.json()["undone"]


async def _undo_merge(w: World, title: str) -> bool:
    """Undo, as Alice, the agent's merge of the item."""
    writes = (await w.client.get("/api/v1/work/agent-changes", auth=w.auth)).json()
    merge = next(
        x
        for x in writes
        if x["changes"][0]["record_id"] == w.ids[title]
        and any(c["field"] == "merged_into_id" for c in x["changes"])
    )
    response = await w.client.post(
        f"/api/v1/work/changes/{merge['id']}/undo", auth=w.auth
    )
    assert response.status_code == 200, response.text
    return response.json()["undone"]


async def _merge(w: World, *pairs: tuple[str, str]) -> dict[str, Any]:
    return await w.call(
        "apply_work_batch",
        changes=[
            {"kind": "merge_work_item", "item": w.refs[a], "into": w.refs[b]}
            for a, b in pairs
        ],
        **SAID,
    )


class TestOwnerMoves:
    async def test_the_tokens_own_task_moves_under_the_others_project_at_once(
        self,
    ) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.add("Porch", "project", owner=w.bob)
            await w.add("Choose a stain", "decision", "Fence")
            task = await w.call(
                "move_work_item",
                item=w.refs["Set posts"],
                type="task",
                parent=w.refs["Porch"],
                **SAID,
            )
            assert task["outcome"] == "applied"
            decision = await w.call(
                "move_work_item",
                item=w.refs["Choose a stain"],
                type="decision",
                parent=w.refs["Porch"],
                **SAID,
            )
            assert decision["outcome"] == "applied"
            kept = await w.item("Choose a stain")
            assert (kept["parent_id"], kept["owner_person_id"]) == (
                w.ids["Porch"],
                w.alice,
            )

    async def test_the_others_project_moves_at_once_and_its_owner_undoes_it(
        self,
    ) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.add("Porch", "project", owner=w.bob)
            out = await w.call(
                "move_work_item",
                item=w.refs["Porch"],
                type="task",
                parent=w.refs["Fence"],
                **SAID,
            )
            assert (out["outcome"], out["type"], out["parent"]) == (
                "applied",
                "task",
                w.refs["Fence"],
            )
            assert out["cleared"] == {"owner_person_id": w.bob}
            moved = await w.item("Porch")
            assert (moved["type"], moved["parent_id"]) == ("task", w.ids["Fence"])
            bob = await login_as_bob(client)
            assert await _undo_write(client, bob, w.ids["Porch"]) is True
            back = await w.item("Porch")
            assert (back["type"], back["parent_id"], back["owner_person_id"]) == (
                "project",
                None,
                w.bob,
            )

    async def test_a_batch_applies_an_owner_changing_move(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.add("Porch", "project", owner=w.bob)
            out = await w.call(
                "apply_work_batch",
                changes=[
                    {"kind": "update_work_item", "item": w.refs["Fence"],
                     "priority": "must"},
                    {"kind": "move_work_item", "item": w.refs["Porch"],
                     "type": "task", "parent": w.refs["Fence"]},
                ],
                **SAID,
            )  # fmt: skip
            assert [c["outcome"] for c in out["changes"]] == ["applied", "applied"]
            assert (await w.read("Fence"))["priority"] == "must"
            assert (await w.item("Porch"))["parent_id"] == w.ids["Fence"]


class TestMerges:
    async def test_several_merge_into_one_and_each_undoes(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            out = await _merge(
                w, ("Hang rails", "Set posts"), ("Level the base", "Set posts")
            )
            assert [c["outcome"] for c in out["changes"]] == ["applied", "applied"]
            for title in ("Hang rails", "Level the base"):
                merged = await w.item(title)
                assert (merged["status"], merged["merged_into_id"]) == (
                    "merged",
                    w.ids["Set posts"],
                )
            writes = (
                await client.get("/api/v1/work/agent-changes", auth=w.auth)
            ).json()
            assert w.ids["Set posts"] not in {
                x["changes"][0]["record_id"] for x in writes
            }
            assert await _undo_merge(w, "Hang rails") is True
            back = await w.item("Hang rails")
            assert (back["status"], back["merged_into_id"]) == ("open", None)
            assert (await w.item("Level the base"))["status"] == "merged"
            found = await w.call("get_work_item", item=w.refs["Hang rails"])
            assert found["title"] == "Hang rails"
            assert await _undo_merge(w, "Level the base") is True
            assert (await w.item("Level the base"))["status"] == "open"

    async def test_undo_is_refused_after_the_kept_item_merges_on(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _merge(w, ("Hang rails", "Set posts"))
            later = await client.post(
                f"/api/v1/work/items/{w.ids['Set posts']}/merge",
                json={"into_id": w.ids["Level the base"], "why": "Same job"},
                auth=w.auth,
            )
            assert later.status_code == 200, later.text
            assert await _undo_merge(w, "Hang rails") is False
            assert (await w.item("Hang rails"))["status"] == "merged"

    async def test_a_former_id_that_moved_again_refuses_until_undone_in_turn(
        self,
    ) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _merge(w, ("Hang rails", "Set posts"))
            await _merge(w, ("Set posts", "Level the base"))
            assert await _undo_merge(w, "Hang rails") is False
            assert await _undo_merge(w, "Set posts") is True
            assert await _undo_merge(w, "Hang rails") is True
            assert (await w.item("Hang rails"))["status"] == "open"

    async def test_the_others_item_merges_at_once_and_its_owner_undoes_it(
        self,
    ) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await w.add("Porch", "project", owner=w.bob)
            await w.add("Paint the porch", "task", "Porch")
            await w.add("Stain the porch", "task", "Porch")
            out = await _merge(w, ("Paint the porch", "Stain the porch"))
            assert out["changes"][0]["outcome"] == "applied"
            assert (await w.item("Paint the porch"))["status"] == "merged"
            bob = await login_as_bob(client)
            assert await _undo_write(client, bob, w.ids["Paint the porch"]) is True
            assert (await w.item("Paint the porch"))["status"] == "open"


class TestNotes:
    async def test_notes_apply_at_once_and_undo(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            out = await w.call(
                "update_work_item",
                item=w.refs["Fence"],
                changes={"notes": "Cedar boards"},
                **SAID,
            )
            assert out["fields"][0]["outcome"] == "applied"
            assert (await w.item("Fence"))["notes"] == "Cedar boards"
            made = await w.call(
                "add_work_item",
                type="task",
                title="Dig holes",
                parent=w.refs["Fence"],
                fields={"notes": "Two feet deep"},
                **SAID,
            )
            assert made["status"] == "open"
            assert await _undo_write(client, w.auth, w.ids["Fence"]) is True
            assert not (await w.item("Fence"))["notes"]


class TestReviewFixes:
    """The second review's findings, each reproduced before its fix."""

    async def test_unmerges_in_one_batch_give_every_former_id_back(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _merge(
                w, ("Hang rails", "Set posts"), ("Set posts", "Level the base")
            )
            assert await _undo_merge(w, "Set posts") is True
            assert await _undo_merge(w, "Hang rails") is True
            kept = await w.call("get_work_item", item=w.refs["Set posts"])
            assert w.refs["Hang rails"] not in kept["former_ids"]
            base = await w.call("get_work_item", item=w.refs["Level the base"])
            assert base["former_ids"] == []

    async def test_a_merged_item_is_not_merged_again(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _merge(w, ("Hang rails", "Set posts"))
            out = await _merge(w, ("Hang rails", "Level the base"))
            assert out.get("code") == "VALIDATION_ERROR", out
            assert "stays merged" in out["error"]


class TestApplyAtOnceReview:
    """The apply-at-once review's findings, each reproduced before its fix."""

    async def test_agents_no_on_its_filed_proposed_item_keeps_the_review_page(
        self,
    ) -> None:
        """An agent files a capture as a task, makes it Proposed, then drops it (a No):
        the No reopens the capture, and the reviewer's agent changes and first view must
        still load."""
        async with mcp_app() as client:
            w = await _world(client)
            capture = await _capture(client, w.auth, w.alice, "Paint the shed")
            filed = await w.call(
                "file_capture", capture=capture, type="task", title="Paint the shed",
                parent=w.refs["Shed"], why="From the notice", dry_run=False,
            )  # fmt: skip
            ref = filed["ref"]
            assert "error" not in await _update(
                client, w.writer, ref, status="proposed"
            )
            dropped = await _update(client, w.writer, ref, status="dropped")
            assert "error" not in dropped, dropped
            changes = await client.get("/api/v1/work/agent-changes", auth=w.auth)
            first = await client.get("/api/v1/work", auth=w.auth)
            assert (changes.status_code, first.status_code) == (200, 200), (
                changes.text,
                first.text,
            )

    async def test_the_other_persons_agent_opening_an_unowned_proposal_reaches_alice(
        self,
    ) -> None:
        """An unowned Proposed project: either person reviews it. Bob's agent opens it,
        which makes Bob its owner. Alice, a reviewer before the write (no owner), must
        still see and undo that owner-changing write."""
        async with mcp_app() as client:
            w = await _world(client)
            made = await client.post(
                "/api/v1/work/items",
                json={"type": "project", "title": "Deck", "why": "plan",
                      "status": "proposed"},
                auth=w.auth,
            )  # fmt: skip
            assert made.status_code == 201, made.text
            deck = made.json()
            item = next(
                i
                for i in (await client.get("/api/v1/work/tracker", auth=w.auth)).json()[
                    "items"
                ]
                if i["id"] == deck
            )
            assert (item["status"], item["owner_person_id"]) == ("proposed", None)
            bobs = await agent_token(client, w.auth, w.bob, write=True, name="bobs")
            ref = next(
                i["ref"]
                for i in (await call(client, bobs, "search_work", query="Deck"))[
                    "items"
                ]
            )
            opened = await _update(client, bobs, ref, status="open")
            assert "error" not in opened, opened
            bob_view = await client.get(
                "/api/v1/work/agent-changes", auth=await login_as_bob(client)
            )
            assert any(x["changes"][0]["record_id"] == deck for x in bob_view.json())
            alice_view = (
                await client.get("/api/v1/work/agent-changes", auth=w.auth)
            ).json()
            assert any(x["changes"][0]["record_id"] == deck for x in alice_view)

    async def test_the_other_persons_agent_may_drop_a_proposed_filed_item(self) -> None:
        """Alice's agent filed her capture as a task, Proposed as filings landed before
        v1.19.0. Bob's agent drops it (a No): every agent write applies on any item from
        either person's token, so the drop must apply."""
        async with mcp_app() as client:
            w = await _world(client)
            capture = await _capture(client, w.auth, w.alice, "Paint the shed")
            filed = await w.call(
                "file_capture", capture=capture, type="task", title="Paint the shed",
                parent=w.refs["Shed"], why="From the notice", dry_run=False,
            )  # fmt: skip
            ref = filed["ref"]
            assert "error" not in await _update(
                client, w.writer, ref, status="proposed"
            )
            bobs = await agent_token(client, w.auth, w.bob, write=True, name="bobs")
            dropped = await _update(client, bobs, ref, status="dropped")
            assert "error" not in dropped, dropped


async def _decision(w: World, decided_by: str | None = None) -> None:
    """Which wood, under Fence, with two options, each with work under it."""
    await w.add("Which wood", "decision", "Fence")
    if decided_by:
        changed = await w.client.patch(
            f"/api/v1/work/items/{w.ids['Which wood']}",
            json={"changes": {"decided_by": decided_by}, "why": "rule"},
            auth=w.auth,
        )
        assert changed.status_code == 200, changed.text
    for option in ("Oak", "Cedar"):
        await w.add(option, "option", "Which wood")
    await w.add("Order cedar", "task", "Cedar")


class TestChoose:
    async def test_an_agent_records_a_choice_at_once_and_its_owner_undoes_it(
        self,
    ) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _decision(w)
            dry = await w.call(
                "choose_work_option",
                decision=w.refs["Which wood"],
                options=[w.refs["Oak"]],
                why="Alice chose oak in chat",
                source="Alice, in chat, 12 December 2026",
            )
            assert (dry["outcome"], dry["status"]) == ("would apply", "final")
            assert (await w.item("Which wood"))["status"] == "open"
            out = await w.call(
                "choose_work_option",
                decision=w.refs["Which wood"],
                options=[w.refs["Oak"]],
                why="Alice chose oak in chat",
                source="Alice, in chat, 12 December 2026",
                dry_run=False,
            )
            assert (out["outcome"], out["status"]) == ("applied", "final")
            statuses = {
                t: (await w.item(t))["status"]
                for t in ("Which wood", "Oak", "Cedar", "Order cedar")
            }
            assert statuses == {
                "Which wood": "final",
                "Oak": "decided",
                "Cedar": "dropped",
                "Order cedar": "dropped",
            }
            tracker = (await client.get("/api/v1/work/tracker", auth=w.auth)).json()
            decided = next(i for i in tracker["items"] if i["title"] == "Which wood")
            assert decided["settled_by"] == [w.alice]
            assert await w.undo_last("Which wood") is True
            assert {
                t: (await w.item(t))["status"]
                for t in ("Which wood", "Oak", "Cedar", "Order cedar")
            } == {
                "Which wood": "open",
                "Oak": "open",
                "Cedar": "open",
                "Order cedar": "open",
            }

    @pytest.mark.parametrize("decided_by", ["both", "<bob>"])
    async def test_a_choice_lands_final_whatever_the_decider_rule(
        self, decided_by: str
    ) -> None:
        """No one is asked to confirm a choice an agent records at a person's request."""
        async with mcp_app() as client:
            w = await _world(client)
            await _decision(w, decided_by=w.bob if decided_by == "<bob>" else "both")
            out = await w.call(
                "choose_work_option",
                decision=w.refs["Which wood"],
                options=[w.refs["Cedar"]],
                why="w",
                source="s",
                dry_run=False,
            )
            assert out["status"] == "final"
            assert (await w.item("Which wood"))["status"] == "final"

    async def test_a_choice_that_breaks_a_rule_is_refused(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _decision(w)
            for options in ([], [w.refs["Oak"], w.refs["Cedar"]], [w.refs["Fence"]]):
                out = await w.call(
                    "choose_work_option",
                    decision=w.refs["Which wood"],
                    options=options,
                    why="w",
                    source="s",
                    dry_run=False,
                )
                assert out.get("code") == "VALIDATION_ERROR", (options, out)
            assert (await w.item("Which wood"))["status"] == "open"


class TestUnmergeReview:
    """The earlier commits' review findings, each reproduced before its fix."""

    async def test_an_undone_merge_leaves_no_former_id_of_its_own(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _merge(w, ("Hang rails", "Set posts"))
            assert await _undo_merge(w, "Hang rails") is True
            assert (await w.read("Hang rails"))["former_ids"] == []
            assert w.refs["Hang rails"] not in (await w.read("Set posts"))["former_ids"]

    async def test_an_undone_merge_never_reopens_under_a_merged_parent(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            await _merge(w, ("Hang rails", "Level the base"))
            done = await client.patch(
                f"/api/v1/work/items/{w.ids['Set posts']}",
                json={"changes": {"status": "dropped"}, "why": "not needed"},
                auth=w.auth,
            )
            assert done.status_code == 200, done.text
            merged = await client.post(
                f"/api/v1/work/items/{w.ids['Fence']}/merge",
                json={"into_id": w.ids["Gate"], "why": "Same job"},
                auth=w.auth,
            )
            assert merged.status_code == 200, merged.text
            assert await _undo_merge(w, "Hang rails") is False
            assert (await w.item("Hang rails"))["status"] == "merged"

    async def test_a_person_cannot_reopen_work_under_a_merged_parent(self) -> None:
        async with mcp_app() as client:
            w = await _world(client)
            for title in ("Set posts", "Hang rails"):
                dropped = await client.patch(
                    f"/api/v1/work/items/{w.ids[title]}",
                    json={"changes": {"status": "dropped"}, "why": "x"},
                    auth=w.auth,
                )
                assert dropped.status_code == 200, dropped.text
            merged = await client.post(
                f"/api/v1/work/items/{w.ids['Fence']}/merge",
                json={"into_id": w.ids["Gate"], "why": "Same job"},
                auth=w.auth,
            )
            assert merged.status_code == 200, merged.text
            reopened = await client.patch(
                f"/api/v1/work/items/{w.ids['Hang rails']}",
                json={"changes": {"status": "open"}, "why": "x"},
                auth=w.auth,
            )
            assert reopened.status_code == 422, reopened.text
            assert "merged" in reopened.text
