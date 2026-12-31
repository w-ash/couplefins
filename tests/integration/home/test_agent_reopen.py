"""v1.21.1: an agent reopens a decision when an owner asks, quoting the owner's words."""

from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.integration.conftest import login_as_bob
from tests.integration.home._home import agent_changes, read_all, read_history
from tests.integration.home.test_agent_face import agent_token, call, mcp_app
from tests.integration.home.test_agent_phases import SAID, World, _world
from tests.integration.home.test_agent_rework import _decision

ASKED = {
    "why": 'Alice asked: "let\'s look at the woods again"',
    "source": "Alice, in chat, 14 December 2026",
    "dry_run": False,
}
DRY = {**ASKED, "dry_run": True}
TITLES = ("Which wood", "Oak", "Cedar", "Order cedar")
SETTLED = {
    "Which wood": "final",
    "Oak": "decided",
    "Cedar": "dropped",
    "Order cedar": "dropped",
}
REOPENED = dict.fromkeys(TITLES, "open")


async def _statuses(w: World) -> dict[str, str]:
    return {t: (await w.item(t))["status"] for t in TITLES}


async def _choose(w: World) -> None:
    out = await w.call(
        "choose_option",
        decision=w.refs["Which wood"],
        options=[w.refs["Oak"]],
        outcome="Oak, it lasts",
        **SAID,
    )
    assert out["status"] == "final", out


async def _settled(w: World) -> None:
    await _decision(w)
    await _choose(w)
    assert await _statuses(w) == SETTLED


async def _reopen(w: World, **said: object) -> dict[str, Any]:
    return await w.call(
        "reopen_decision", decision=w.refs["Which wood"], **(said or ASKED)
    )


async def _alice(w: World, path: str, **body: object) -> None:
    response = await w.client.post(
        f"/api/v1/home/decisions/{w.ids['Which wood']}/{path}",
        json={"why": "her call", **body},
        auth=w.auth,
    )
    assert response.status_code == 200, response.text


async def _settled_by(w: World) -> list[str]:
    whole = await read_all()
    return next(i for i in whole["items"] if i["title"] == "Which wood")["settled_by"]


async def test_a_dry_run_lists_what_would_open_and_the_call_opens_it() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await _settled(w)

        dry = await _reopen(w, **DRY)
        assert (dry["outcome"], dry["status"], dry["was"]) == (
            "would apply",
            "open",
            "final",
        )
        assert [(r["ref"], r["type"], r["was"]) for r in dry["reopened"]] == [
            (w.refs["Oak"], "option", "decided"),
            (w.refs["Cedar"], "option", "dropped"),
            (w.refs["Order cedar"], "task", "dropped"),
        ]
        assert "undo_url" not in dry
        assert await _statuses(w) == SETTLED

        out = await _reopen(w)
        assert (out["outcome"], out["reopened"]) == ("applied", dry["reopened"])
        assert out["undo_url"].endswith("/home/review")
        assert await _statuses(w) == REOPENED
        assert (await w.item("Which wood"))["outcome"] == "Oak, it lasts"


async def test_work_that_started_stays_dropped_and_is_not_listed() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await _decision(w)
        await w.call(
            "set_item_date", item=w.refs["Order cedar"], kind="started",
            value="2026-12-01", **SAID,
        )  # fmt: skip
        await _choose(w)
        out = await _reopen(w)
        assert [r["ref"] for r in out["reopened"]] == [w.refs["Oak"], w.refs["Cedar"]]
        assert (await w.item("Order cedar"))["status"] == "dropped"


async def test_what_comes_after_the_decision_waits_on_it_again() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await _decision(w)
        await w.call(
            "add_blocker", item=w.refs["Hang rails"], blocker=w.refs["Which wood"],
            **SAID,
        )  # fmt: skip
        await _choose(w)
        assert (await w.read("Hang rails"))["state"] == "ready"
        await _reopen(w)
        assert (await w.read("Hang rails"))["state"] == "blocked"


@pytest.mark.parametrize("dry_run", [True, False])
async def test_without_the_owners_words_it_is_refused(dry_run: bool) -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await _settled(w)
        out = await _reopen(
            w, why="Prices changed", source="invoice 12", dry_run=dry_run
        )
        assert out["code"] == "VALIDATION_ERROR"
        assert "owner's own words" in out["error"]
        assert await _statuses(w) == SETTLED


async def test_each_change_names_the_agent_its_person_and_the_words() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await _settled(w)
        await _reopen(w, **ASKED, agent_label="wood-bot")
        for title in TITLES:
            newest = next(
                c
                for c in await read_history(client, w.auth, w.ids[title])
                if c["field"] == "status"
            )
            assert newest["new_value"] == "open"
            assert (newest["actor_kind"], newest["for_person_id"]) == ("agent", w.alice)
            assert newest["agent_label"] == "wood-bot"
            assert (newest["why"], newest["source"]) == (ASKED["why"], ASKED["source"])


@pytest.mark.parametrize("title", TITLES)
async def test_one_undo_takes_the_whole_reopening_back(title: str) -> None:
    """From any part of it; the choice stands again, by who made it, with its own
    Undo."""
    async with mcp_app() as client:
        w = await _world(client)
        await _settled(w)
        await _reopen(w)
        assert await w.undo_last(title) is True
        assert await _statuses(w) == SETTLED
        assert await _settled_by(w) == [w.alice]

        assert await w.undo_last("Which wood") is True
        assert await _statuses(w) == REOPENED
        assert await agent_changes(w.alice) == []


async def test_undo_writes_nothing_once_the_decision_moved_on() -> None:
    """Also when the statuses are the same again: Alice chose and reopened since."""
    async with mcp_app() as client:
        w = await _world(client)
        await _settled(w)
        await _reopen(w)
        await _alice(w, "choose", option_ids=[w.ids["Cedar"]])
        assert await w.undo_last("Which wood") is False
        assert (await w.item("Cedar"))["status"] == "decided"
        await _alice(w, "reopen")
        assert await w.undo_last("Which wood") is False
        assert await _statuses(w) == REOPENED


@pytest.mark.parametrize("change", ["move", "retype", "add", "outcome", "delete"])
async def test_undo_writes_nothing_when_the_choice_would_not_come_back_whole(
    change: str,
) -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await _settled(w)
        await _reopen(w)
        if change == "add":
            await w.add("Pine", "option", "Which wood")
        elif change == "delete":
            await w.call("delete_item", item=w.refs["Oak"], **SAID)
        elif change == "outcome":
            await w.call(
                "update_item", item=w.refs["Which wood"],
                changes={"outcome": "Leaning to cedar"}, **SAID,
            )  # fmt: skip
        else:
            await w.add("Which stain", "decision", "Fence")
            to = (
                {"type": "option", "parent": w.refs["Which stain"]}
                if change == "move"
                else {"type": "task", "parent": w.refs["Fence"]}
            )
            await w.call("move_item", item=w.refs["Oak"], **to, **SAID)
        assert await w.undo_last("Cedar") is False
        assert (await w.item("Which wood"))["status"] == "open"
        assert (await w.item("Cedar"))["status"] == "open"


async def test_a_change_undone_since_does_not_stop_the_undo() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await _settled(w)
        await _reopen(w)
        await w.call(
            "move_item", item=w.refs["Order cedar"], type="task",
            parent=w.refs["Oak"], **SAID,
        )  # fmt: skip
        assert await w.undo_last("Order cedar") is True
        assert await w.undo_last("Which wood") is True
        assert await _statuses(w) == SETTLED


async def test_a_move_put_back_and_then_made_again_stops_the_undo() -> None:
    """The agent takes its move of Oak back, and Alice undoes that: Oak is away."""
    async with mcp_app() as client:
        w = await _world(client)
        await _settled(w)
        await w.add("Which stain", "decision", "Fence")
        await _reopen(w)
        move = {
            "kind": "move_item",
            "item": w.refs["Oak"],
            "type": "option",
            "parent": w.refs["Which stain"],
        }
        batch = (await w.call("apply_batch", changes=[move], **SAID))["batch"]
        await w.call("undo_batch", batch=batch, **SAID)
        assert await w.undo_last("Oak") is True
        assert (await w.item("Oak"))["parent_id"] == w.ids["Which stain"]
        assert await w.undo_last("Which wood") is False
        assert (await w.item("Which wood"))["status"] == "open"


async def test_a_choice_made_and_undone_since_does_not_stop_the_undo() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await _settled(w)
        await _reopen(w)
        await w.call(
            "choose_option", decision=w.refs["Which wood"],
            options=[w.refs["Cedar"]], **SAID,
        )  # fmt: skip
        assert await w.undo_last("Which wood") is True
        assert await _statuses(w) == REOPENED
        assert await w.undo_last("Which wood") is True
        assert await _statuses(w) == SETTLED


@pytest.mark.parametrize("erased", [False, True])
async def test_a_choice_only_in_words_comes_back_unless_an_option_was_erased(
    erased: bool, db_session: AsyncSession
) -> None:
    """An imported decision can be settled with none of its options chosen."""
    async with mcp_app() as client:
        w = await _world(client)
        await _settled(w)
        await db_session.execute(
            text("UPDATE items SET status = 'dropped' WHERE id = :id"),
            {"id": w.ids["Oak"]},
        )
        await db_session.commit()
        await _reopen(w)
        if erased:
            await w.call("delete_item", item=w.refs["Cedar"], **SAID)
        assert await w.undo_last("Which wood") is not erased


async def test_an_added_option_taken_back_does_not_stop_the_undo() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await _settled(w)
        await _reopen(w)
        await w.call(
            "add_item", type="option", title="Pine", parent=w.refs["Which wood"],
            **SAID,
        )  # fmt: skip
        [pine] = [i for i in (await read_all())["items"] if i["title"] == "Pine"]
        w.ids["Pine"] = pine["id"]
        assert await w.undo_last("Which wood") is False
        assert await w.undo_last("Pine") is True
        assert await w.undo_last("Which wood") is True
        assert await _statuses(w) == SETTLED


async def test_undo_writes_nothing_once_the_only_option_was_erased() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await w.add("Which wood", "decision", "Fence")
        await w.add("Oak", "option", "Which wood")
        await _choose(w)
        await _reopen(w)
        await w.call("delete_item", item=w.refs["Oak"], **SAID)
        assert await w.undo_last("Which wood") is False


async def test_an_inner_decision_reopened_and_put_back_does_not_stop_the_undo() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await _decision(w)
        await w.add("Which finish", "decision", "Oak")
        await w.call(
            "choose_option", decision=w.refs["Which finish"], outcome="Oil", **SAID
        )
        await _choose(w)
        await _reopen(w)
        await w.call("reopen_decision", decision=w.refs["Which finish"], **ASKED)
        assert await w.undo_last("Which finish") is True
        assert await w.undo_last("Which wood") is True
        assert await _statuses(w) == SETTLED
        assert (await w.item("Which finish"))["status"] == "final"


async def test_undo_writes_nothing_once_an_inner_decision_was_reopened() -> None:
    """Wax, dropped under an inner decision, opened with the outer one: Undo would drop
    it under an inner decision now open."""
    async with mcp_app() as client:
        w = await _world(client)
        await _decision(w)
        await w.add("Which finish", "decision", "Oak")
        for option in ("Oil", "Wax"):
            await w.add(option, "option", "Which finish")
        await w.call(
            "choose_option", decision=w.refs["Which finish"],
            options=[w.refs["Oil"]], **SAID,
        )  # fmt: skip
        await _choose(w)
        await _reopen(w)
        assert (await w.item("Wax"))["status"] == "open"
        await w.call("reopen_decision", decision=w.refs["Which finish"], **ASKED)
        assert await w.undo_last("Which wood") is False
        assert (await w.item("Wax"))["status"] == "open"


async def test_an_option_merged_since_the_choice_stays_merged() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await _settled(w)
        merge = {"kind": "merge_item", "item": w.refs["Cedar"], "into": w.refs["Oak"]}
        await w.call("apply_batch", changes=[merge], **SAID)
        out = await _reopen(w)
        assert [r["ref"] for r in out["reopened"]] == [w.refs["Oak"]]
        assert (await w.item("Cedar"))["status"] == "merged"


async def test_a_choice_on_a_final_decision_says_who_may_have_it_reopened() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await _settled(w)
        out = await w.call(
            "choose_option", decision=w.refs["Which wood"],
            options=[w.refs["Cedar"]], **SAID,
        )  # fmt: skip
        assert "only when an owner asks" in out["error"]
        assert await _statuses(w) == SETTLED


async def test_an_undone_reopening_leaves_the_confirm_with_the_other_person() -> None:
    """Alice chose, and Bob's Undo of the reopening is not a choice of his: Bob
    confirms, Alice does not."""
    async with mcp_app() as client:
        w = await _world(client)
        await _decision(w, "both")
        await w.client.patch(
            f"/api/v1/home/items/{w.ids['Which wood']}",
            json={"changes": {"owner_person_id": w.bob}, "why": "his now"},
            auth=w.auth,
        )
        await _alice(w, "choose", option_ids=[w.ids["Oak"]])
        out = await _reopen(w)
        assert out["was"] == "decided"
        bob = await login_as_bob(client)
        write = next(
            x
            for x in await agent_changes(w.bob)
            if x["changes"][0]["record_id"] == w.ids["Which wood"]
        )
        undone = await client.post(f"/api/v1/home/changes/{write['id']}/undo", auth=bob)
        assert undone.json()["undone"] is True, undone.text
        assert (await w.item("Which wood"))["status"] == "decided"
        assert await _settled_by(w) == [w.alice]
        path = f"/api/v1/home/decisions/{w.ids['Which wood']}/confirm"
        own = await client.post(path, json={"why": "yes"}, auth=w.auth)
        assert own.status_code == 422, own.text
        confirmed = await client.post(path, json={"why": "yes"}, auth=bob)
        assert confirmed.status_code == 200, confirmed.text


@pytest.mark.parametrize("title", ["Which wood", "Oak", "Hang rails"])
async def test_only_a_settled_decision_reopens(title: str) -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await _decision(w)
        out = await w.call("reopen_decision", decision=w.refs[title], **ASKED)
        assert out["code"] == "VALIDATION_ERROR"
        assert "Only a decided or final decision" in out["error"]
        assert await agent_changes(w.alice) == []


async def test_a_plain_status_write_names_the_tool_and_changes_nothing() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await _settled(w)
        for title in ("Which wood", "Oak"):
            out = await w.call(
                "update_item", item=w.refs[title], changes={"status": "open"}, **ASKED
            )
            assert out["code"] == "VALIDATION_ERROR"
            assert "reopen_decision" in out["error"]
            assert "only when an owner asks" in out["error"]
        assert await _statuses(w) == SETTLED


async def test_undo_batch_does_not_take_a_choice_back() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await _settled(w)
        for write in await agent_changes(w.alice):
            out = await w.call("undo_batch", batch=write["changes"][0]["id"], **SAID)
            assert out["code"] == "VALIDATION_ERROR", out
        assert await _statuses(w) == SETTLED


async def test_a_read_token_cannot_reopen() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await _settled(w)
        reader = await agent_token(client, w.auth, w.alice, write=False, name="reader")
        out = await call(
            client, reader, "reopen_decision", decision=w.refs["Which wood"], **ASKED
        )
        assert out["code"] == "FORBIDDEN"
        assert await _statuses(w) == SETTLED
