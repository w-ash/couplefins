"""v1.20.5: undo_batch takes back a whole apply_batch, all or nothing, through the undo
the review page uses; apply_batch answers the id it takes."""

from collections import Counter
from datetime import date
from itertools import count
import os
import random
from typing import Any
from uuid import UUID

from attrs import define
import pytest

from src.application.runner import execute_use_case
from src.application.use_cases._shared.home_writes import Actor, WriteContext
from src.application.use_cases.home.agent_writes import (
    AgentMergeCommand,
    AgentMoveCommand,
    AgentOrderCommand,
    AgentRecordCommand,
    BatchStep,
    agent_apply_batch,
    agent_undo_batch,
)
from src.application.use_cases.home.items import update_item
from src.application.use_cases.home.reads import read_home
from src.application.use_cases.home.undo import undo_batch
from src.application.use_cases.home.undo_records import call_changes
from src.domain.entities.home import Change, Item, ItemType, Phase
from src.domain.exceptions import DomainError, ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from tests.integration.home._home import agent_changes
from tests.integration.home.test_agent_face import agent_token, call, mcp_app
from tests.integration.home.test_agent_phases import SAID, World, _world

DRY = {k: v for k, v in SAID.items() if k != "dry_run"}


async def _batch(w: World, *changes: dict[str, object]) -> str:
    out = await w.call("apply_batch", changes=list(changes), **SAID)
    assert isinstance(out.get("batch"), str), out
    return out["batch"]


async def _patch(w: World, title: str, changes: dict[str, object]) -> None:
    """Alice changes the item's fields on the Home pages."""
    response = await w.client.patch(
        f"/api/v1/home/items/{w.ids[title]}",
        json={"why": "Alice's call", "changes": changes},
        auth=w.auth,
    )
    assert response.status_code == 200, response.text


def _move(w: World, title: str, kind: str, parent: str | None) -> dict[str, object]:
    return {
        "kind": "move_item",
        "item": w.refs[title],
        "type": kind,
        "parent": w.refs[parent] if parent else None,
    }


async def _call_of(change_id: str) -> list[Change]:
    """Every change of the call that made the change, newest first."""

    async def read(uow: UnitOfWorkProtocol) -> list[Change]:
        change = await uow.changes.get_by_id(UUID(change_id))
        assert change is not None
        return await call_changes(uow, change.actor_kind, change.at, change.token_name)

    return await execute_use_case(read)


async def _under(w: World, title: str) -> list[str]:
    return [u.split(" ", 1)[1] for u in (await w.read(title))["under"]]


async def _items(w: World, *titles: str) -> list[dict[str, Any]]:
    return [await w.item(t) for t in titles]


async def test_two_moves_out_come_back_in_order() -> None:
    """Fence's steps A, B, C; a batch moves A out, then B; the undo gives A, B, C, which
    a second batch of the old values put back as A, C, B."""
    async with mcp_app() as client:
        w = await _world(client)
        await w.add("Paint", "task", "Fence")
        fence, shed = await _under(w, "Fence"), await _under(w, "Shed")
        assert [u.split(" (")[0] for u in fence] == ["Set posts", "Hang rails", "Paint"]
        batch = await _batch(
            w,
            _move(w, "Set posts", "task", "Shed"),
            _move(w, "Hang rails", "task", "Shed"),
        )
        out = await w.call("undo_batch", batch=batch, **SAID)
        assert out["outcome"] == "applied"
        assert await _under(w, "Fence") == fence
        assert await _under(w, "Shed") == shed
        assert await w.positions("Set posts", "Hang rails", "Paint") == [0, 1, 2]
        assert out["restored"][0] == {
            "ref": w.refs["Set posts"],
            "fields": [
                {"field": "parent_id", "old": w.ids["Shed"], "new": w.ids["Fence"]},
                {"field": "position", "old": "1", "new": "0"},
            ],
        }
        assert out["left"] == []
        assert out["undo_url"].endswith("/home/review")


async def test_an_owner_and_a_pick_a_move_cleared_come_back() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await w.add("Stain", "decision", "Shed", owner=w.bob)
        await _patch(w, "Stain", {"pick": "any"})
        before = await _items(w, "Gate", "Stain")
        out = await w.call(
            "apply_batch",
            changes=[
                _move(w, "Gate", "task", "Fence"),
                _move(w, "Stain", "task", "Shed"),
            ],
            **SAID,
        )
        assert [c["cleared"] for c in out["changes"]] == [
            {"owner_person_id": w.alice},
            {"pick": "any", "owner_person_id": w.bob},
        ]
        await w.call("undo_batch", batch=out["batch"], **SAID)
        assert await _items(w, "Gate", "Stain") == before


async def test_a_merge_comes_back() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        before = await _items(w, "Set posts", "Hang rails")
        batch = await _batch(
            w,
            {"kind": "merge_item", "item": w.refs["Set posts"],
             "into": w.refs["Hang rails"]},
        )  # fmt: skip
        merged = await w.read("Hang rails")
        assert w.refs["Set posts"] in merged["former_ids"]
        out = await w.call("undo_batch", batch=batch, **SAID)
        assert out["restored"] == [
            {
                "ref": w.refs["Set posts"],
                "fields": [
                    {"field": "status", "old": "merged", "new": "open"},
                    {"field": "merged_into_id", "old": w.ids["Hang rails"],
                     "new": None},
                ],
            },
            {"ref": w.refs["Hang rails"], "fields": []},
        ]  # fmt: skip
        assert await _items(w, "Set posts", "Hang rails") == before
        assert (await w.read("Hang rails"))["former_ids"] == []


async def test_the_unmerge_row_offers_no_undo_and_refuses_one() -> None:
    """An unmerge the undo of a batch wrote is on the review page with no Undo; a
    direct undo of it, as Alice or by undo_batch, is refused in words."""
    async with mcp_app() as client:
        w = await _world(client)
        batch = await _batch(
            w,
            {"kind": "merge_item", "item": w.refs["Set posts"],
             "into": w.refs["Hang rails"]},
        )  # fmt: skip
        await w.call("undo_batch", batch=batch, **SAID)
        after = await _items(w, "Set posts", "Hang rails")
        row = next(
            r
            for r in await agent_changes(w.alice)
            if r["changes"][0]["record_id"] == w.ids["Set posts"]
        )
        assert row["undoable"] is False
        unmerge = row["changes"][0]["id"]
        refused = await client.post(f"/api/v1/home/changes/{unmerge}/undo", auth=w.auth)
        assert refused.status_code == 422, refused.text
        assert "An unmerge is not undone: merge again" in refused.text
        out = await w.call("undo_batch", batch=unmerge, **SAID)
        assert out == {
            "error": f"{w.refs['Set posts']}: An unmerge is not undone: merge again",
            "code": "VALIDATION_ERROR",
        }
        assert await _items(w, "Set posts", "Hang rails") == after


async def test_phase_changes_come_back_and_an_added_phase_stays() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await w.call("set_phase", name="Spring", position=1, **SAID)
        spring = (await w.phases())[0]
        batch = await _batch(
            w,
            {"kind": "set_phase", "phase": "Spring", "name": "Summer",
             "starts_on": "2027-06-01"},
            {"kind": "set_phase", "name": "Autumn", "position": 2},
            {"kind": "update_item", "item": w.refs["Fence"], "phase": "Autumn"},
        )  # fmt: skip
        out = await w.call("undo_batch", batch=batch, **SAID)
        phases = await w.phases()
        assert phases[0] == spring
        autumn = phases[1]
        assert autumn["name"] == "Autumn"
        assert out["left"] == [{"id": autumn["id"], "name": "Autumn"}]
        assert (await w.item("Fence"))["phase_id"] is None
        assert out["restored"][0] == {
            "phase": {"id": spring["id"], "name": "Spring"},
            "fields": [
                {"field": "name", "old": "Summer", "new": "Spring"},
                {"field": "starts_on", "old": "2027-06-01", "new": None},
            ],
        }


async def test_a_change_since_refuses_and_names_it() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        batch = await _batch(
            w,
            _move(w, "Set posts", "project", None),
            {"kind": "update_item", "item": w.refs["Gate"], "priority": "must"},
        )
        await _patch(w, "Set posts", {"owner_person_id": w.bob})
        after = await _items(w, "Set posts", "Gate")
        out = await w.call("undo_batch", batch=batch, **SAID)
        assert out == {
            "error": "Changed since this batch, so nothing was undone: "
            f"{w.refs['Set posts']} owner_person_id: batch {w.alice}, now {w.bob}",
            "code": "VALIDATION_ERROR",
        }
        assert await _items(w, "Set posts", "Gate") == after


async def test_a_write_after_the_check_is_named_and_keeps_nothing() -> None:
    """Alice's write lands between the check, on items read before it, and the undo:
    the refusal still names the field, and nothing is undone."""
    async with mcp_app() as client:
        w = await _world(client)
        batch = await _batch(w, _move(w, "Set posts", "project", None))

        async def read(
            uow: UnitOfWorkProtocol,
        ) -> tuple[dict[UUID, Item], dict[UUID, Phase]]:
            return (
                {i.id: i for i in await uow.items.list_all()},
                {p.id: p for p in await uow.phases.list_all()},
            )

        items, phases = await execute_use_case(read)
        await _patch(w, "Set posts", {"owner_person_id": w.bob})
        after = await _items(w, "Set posts")
        with pytest.raises(ValidationError) as refused:
            await execute_use_case(
                undo_batch, _agent(w.alice), UUID(batch), items, phases
            )
        assert str(refused.value) == (
            "Changed since this batch, so nothing was undone: "
            f"{w.refs['Set posts']} owner_person_id: batch {w.alice}, now {w.bob}"
        )
        assert await _items(w, "Set posts") == after


async def test_a_position_changed_since_does_not_stop_it() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        batch = await _batch(w, _move(w, "Set posts", "task", "Shed"))
        await w.place("Set posts", 0)
        out = await w.call("undo_batch", batch=batch, **SAID)
        assert out["outcome"] == "applied"
        assert await w.positions("Set posts", "Hang rails", "Level the base") == [
            0,
            1,
            0,
        ]


async def test_a_merge_whose_kept_item_merged_on_is_refused() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        first = await _batch(
            w,
            {"kind": "merge_item", "item": w.refs["Set posts"],
             "into": w.refs["Hang rails"]},
        )  # fmt: skip
        await _batch(
            w,
            {
                "kind": "merge_item",
                "item": w.refs["Hang rails"],
                "into": w.refs["Gate"],
            },
        )
        after = await _items(w, "Set posts", "Hang rails", "Gate")
        out = await w.call("undo_batch", batch=first, **SAID)
        assert out == {
            "error": "Changed since this batch, so nothing was undone: "
            f"{w.refs['Set posts']}'s merge (what it merged into, or its parent, "
            "merged since)",
            "code": "VALIDATION_ERROR",
        }
        assert await _items(w, "Set posts", "Hang rails", "Gate") == after
        assert {c.state for c in await _call_of(first)} == {"applied"}


async def test_part_undone_on_the_review_page_is_refused() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        batch = await _batch(
            w,
            {"kind": "update_item", "item": w.refs["Fence"], "priority": "must"},
            _move(w, "Set posts", "task", "Shed"),
        )
        assert await w.undo_last("Fence") is True
        after = await _items(w, "Fence", "Set posts")
        out = await w.call("undo_batch", batch=batch, **SAID)
        assert out == {
            "error": "Part of this batch was undone on the review page: "
            f"{w.refs['Fence']}",
            "code": "VALIDATION_ERROR",
        }
        assert await _items(w, "Fence", "Set posts") == after


async def test_undoing_twice_is_refused() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        batch = await _batch(w, _move(w, "Set posts", "task", "Shed"))
        await w.call("undo_batch", batch=batch, **SAID)
        after = await _items(w, "Set posts")
        out = await w.call("undo_batch", batch=batch, **SAID)
        assert out == {
            "error": "This batch is undone already",
            "code": "VALIDATION_ERROR",
        }
        assert await _items(w, "Set posts") == after


async def test_the_dry_run_is_the_default_and_keeps_nothing() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        batch = await _batch(w, _move(w, "Set posts", "task", "Shed"))
        after = await _items(w, "Set posts", "Level the base")
        out = await w.call("undo_batch", batch=batch, **DRY)
        assert out["dry_run"] is True
        assert out["outcome"] == "would apply"
        assert "undo_url" not in out
        assert [f["field"] for f in out["restored"][0]["fields"]] == [
            "parent_id",
            "position",
        ]
        assert await _items(w, "Set posts", "Level the base") == after
        assert {c.state for c in await _call_of(batch)} == {"applied"}


async def test_another_agent_write_token_may_undo_it() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        batch = await _batch(w, _move(w, "Set posts", "task", "Shed"))
        bobs = await agent_token(client, w.auth, w.bob, write=True, name="bobs")
        out = await call(client, bobs, "undo_batch", batch=batch, **SAID)
        assert out["outcome"] == "applied"
        assert (await w.item("Set posts"))["parent_id"] == w.ids["Fence"]
        undo = [c for c in await _call_of(batch) if c.state == "undone"]
        assert len(undo) == 2


async def test_an_id_that_names_no_batch_is_refused() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await _patch(w, "Fence", {"priority": "must"})
        dated = await w.call(
            "set_item_date", item=w.refs["Fence"], kind="finish",
            value="2027-05-01", **SAID,
        )  # fmt: skip
        assert "error" not in dated, dated

        async def newest(uow: UnitOfWorkProtocol) -> list[Change]:
            return [
                next(c for c in await uow.changes.list_by_actor(kind))
                for kind in ("person", "agent")
            ]

        for change in await execute_use_case(newest):
            out = await w.call("undo_batch", batch=str(change.id), **SAID)
            assert out == {
                "error": "This id names no batch",
                "code": "VALIDATION_ERROR",
            }
        unknown = "00000000-0000-4000-8000-000000000000"
        out = await w.call("undo_batch", batch=unknown, **SAID)
        assert out["code"] == "NOT_FOUND"


async def test_apply_batch_answers_its_id() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        order = {"kind": "update_item", "item": w.refs["Fence"], "priority": "must"}
        dry = await w.call("apply_batch", changes=[order], **DRY)
        assert dry["batch"] is None
        out = await w.call("apply_batch", changes=[order], **SAID)
        made = await _call_of(out["batch"])
        assert made[-1].id == UUID(out["batch"])
        same = await w.call("apply_batch", changes=[order], **SAID)
        assert same["count"] == 1
        assert same["batch"] is None


async def test_the_undo_is_the_agents_write_on_the_review_page() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        batch = await _batch(
            w,
            _move(w, "Set posts", "task", "Shed"),
            {"kind": "update_item", "item": w.refs["Fence"], "priority": "must"},
        )
        made = {c.id for c in await _call_of(batch)}
        undo = await w.call(
            "undo_batch", batch=batch, **{**SAID, "agent_label": "tidier"}
        )
        writes = await agent_changes(w.alice)
        shown = [c for write in writes for c in write["changes"]]
        assert not made & {UUID(c["id"]) for c in shown}
        undone_by = [c for c in shown if c["reverses_change_id"]]
        assert {UUID(c["reverses_change_id"]) for c in undone_by} <= made
        assert {(c["field"], c["agent_label"]) for c in undone_by} == {
            ("parent_id", "tidier"),
            ("position", "tidier"),
            ("priority", "tidier"),
        }
        assert {r.get("ref") for r in undo["restored"]} == {
            w.refs["Set posts"],
            w.refs["Fence"],
        }
        # A person's Undo of the undo puts the batch's value back.
        assert await w.undo_last("Fence") is True
        assert (await w.read("Fence"))["priority"] == "must"


# The property test: random batches, each taken back, the house compared field by
# field with the state before. Between some batches and their undo, Alice gives an
# owned item another owner: the undo refuses when the batch set that owner, and
# otherwise leaves her change alone.
_RUNS: int = int(os.environ.get("UNDO_BATCH_RUNS", "25"))
_SEED: int = int(os.environ.get("UNDO_BATCH_SEED", "20261220"))
_OWNED = frozenset({"project", "decision"})


def _agent(alice: str) -> WriteContext:
    return WriteContext(
        Actor(
            kind="agent",
            channel="mcp",
            for_person_id=UUID(alice),
            token_name="checker",
            role="agent-write",
        ),
        why="Putting the work in order",
        source="Alice, in chat, 12 December 2026",
    )


@define(frozen=True, slots=True)
class _State:
    """Every item's order fields, by ref, its former IDs, and every phase."""

    items: dict[int, tuple[object, ...]]
    ids: dict[int, UUID]
    former_ids: dict[UUID, list[str]]
    phases: dict[UUID, tuple[object, ...]]


async def _state() -> _State:
    read = await execute_use_case(read_home)
    return _State(
        {
            i.ref: (
                i.type,
                i.parent_id,
                i.pick,
                i.owner_person_id,
                i.phase_id,
                i.priority,
                i.position,
                i.status,
                i.merged_into_id,
            )
            for i in read.items.values()
        },
        {i.ref: i.id for i in read.items.values()},
        {k: sorted(v) for k, v in read.former_ids.items() if v},
        {p.id: (p.name, p.position, p.starts_on, p.ends_on) for p in read.phases},
    )


async def _house(w: World) -> None:
    """Phases in order, projects across phases and priorities with steps, owned by
    Alice and Bob, and a pick-any decision with options."""
    for title, kind, parent in [
        ("Paint", "task", "Fence"),
        ("Frame walls", "task", "Shed"),
        ("Deck", "project", None),
        ("Sand", "task", "Deck"),
        ("Stain", "task", "Deck"),
        ("Wood", "decision", "Deck"),
        ("Cedar", "option", "Wood"),
        ("Teak", "option", "Wood"),
        ("Oak", "option", "Wood"),
    ]:
        await w.add(title, kind, parent, owner=w.bob if title == "Deck" else None)
    await _patch(w, "Wood", {"pick": "any"})
    await _patch(w, "Shed", {"owner_person_id": w.bob})
    await _batch(
        w,
        {"kind": "set_phase", "name": "Now", "position": 0},
        {"kind": "set_phase", "name": "Next", "position": 1},
        {"kind": "set_phase", "name": "Later", "position": 2},
        {"kind": "update_item", "item": w.refs["Fence"], "phase": "Now",
         "priority": "must"},
        {"kind": "update_item", "item": w.refs["Shed"], "phase": "Now",
         "priority": "should"},
        {"kind": "update_item", "item": w.refs["Deck"], "phase": "Next"},
    )  # fmt: skip


_TYPES: tuple[ItemType, ...] = ("project", "task", "decision", "option")
# A set_phase step's ctx: the batch gives each step its own.
_NO_CTX = WriteContext(Actor(kind="system", channel="migration"), why="-")


def _steps(rng: random.Random, state: _State, fresh: count[int]) -> list[BatchStep]:
    """One to twelve random steps of all four kinds, against the state before the
    batch."""
    refs = [r for r, v in sorted(state.items.items()) if v[7] != "merged"]
    ids = [str(state.ids[r]) for r in refs]
    projects = [str(state.ids[r]) for r in refs if state.items[r][0] == "project"]
    decisions = [str(state.ids[r]) for r in refs if state.items[r][0] == "decision"]
    phases = sorted(str(p[0]) for p in state.phases.values())
    steps: list[BatchStep] = []
    for _ in range(rng.randint(1, 12)):
        ref = rng.choice(refs)
        item = str(state.ids[ref])
        kind = rng.choices(("order", "move", "merge", "phase"), (4, 3, 1, 2))[0]
        if kind == "order":
            changes: dict[str, object] = {"position": rng.randint(0, 4)}
            if state.items[ref][0] == "project" and rng.random() < 0.7:
                changes = rng.choice([
                    {"phase": rng.choice([None, *phases])},
                    {"priority": rng.choice([None, "must", "should", "could"])},
                    changes,
                ])
            steps.append(AgentOrderCommand(item, changes))
        elif kind == "move":
            to = rng.choices(_TYPES, (2, 5, 1, 1))[0]
            # Only to a parent the house holds now: refused undos let it drift.
            parents = {"project": [None], "decision": projects, "option": decisions}
            if found := parents.get(to, ids):
                steps.append(AgentMoveCommand(item, to, rng.choice(found)))
        elif kind == "merge":
            steps.append(AgentMergeCommand(item, rng.choice(ids)))
        elif rng.random() < 0.3 or not phases:
            changes = {"name": f"Phase {next(fresh)}", "position": rng.randint(0, 9)}
            steps.append(AgentRecordCommand(_NO_CTX, None, changes))
        else:
            changes = rng.choice([
                {"name": f"Phase {next(fresh)}"},
                {"position": rng.randint(0, 9)},
                {"starts_on": date(2027, rng.randint(1, 6), 1)},
                {"ends_on": rng.choice([None, date(2027, rng.randint(7, 12), 1)])},
            ])
            steps.append(AgentRecordCommand(_NO_CTX, rng.choice(phases), changes))
    return steps


async def _new_owner(
    rng: random.Random, w: World, state: _State
) -> tuple[int, UUID] | None:
    """Now and then, Alice gives an open project or decision the other owner: its ref
    and the owner it gets."""
    owned = [
        r for r, v in sorted(state.items.items()) if v[0] in _OWNED and v[7] == "open"
    ]
    if rng.random() > 0.25 or not owned:
        return None
    ref = rng.choice(owned)
    owner = UUID(w.bob if str(state.items[ref][3]) == w.alice else w.alice)
    ctx = WriteContext(Actor.person(UUID(w.alice)), why="Alice's call")
    await execute_use_case(update_item, ctx, state.ids[ref], {"owner_person_id": owner})
    return ref, owner


async def _round(rng: random.Random, w: World, fresh: count[int]) -> str:
    """One random batch, then its undo: whether the batch was refused or changed
    nothing (skipped), was taken back, or its undo refused (refused)."""
    before = await _state()
    try:
        done = await execute_use_case(
            agent_apply_batch, _agent(w.alice), _steps(rng, before, fresh)
        )
    except DomainError:
        assert await _state() == before
        return "skipped"
    if done.batch is None:
        return "skipped"
    changed = await _new_owner(rng, w, await _state())
    after = await _state()
    batch = str(done.batch)
    if changed and any(
        c.record_id == after.ids[changed[0]] and c.field == "owner_person_id"
        for c in await _call_of(batch)
    ):
        with pytest.raises(ValidationError, match="owner_person_id: batch"):
            await execute_use_case(agent_undo_batch, _agent(w.alice), done.batch)
        assert await _state() == after
        return "refused"
    undo = _agent(w.alice)
    result = await execute_use_case(agent_undo_batch, undo, done.batch)
    expected = dict(before.items)
    if changed:
        ref, owner = changed
        expected[ref] = (*expected[ref][:3], owner, *expected[ref][4:])
    now = await _state()
    added = after.phases.keys() - before.phases.keys()
    assert {p.id for p in result.left} == added
    assert now.items == expected
    assert now.former_ids == before.former_ids
    assert {k: v for k, v in now.phases.items() if k not in added} == before.phases
    made = await _call_of(batch)
    assert {c.state for c in made if c.record_id not in added} <= {"undone"}
    undone = await execute_use_case(call_changes, "agent", undo.at, "checker")
    assert {c.reverses_change_id for c in undone} <= {c.id for c in made}
    return "taken back"


@pytest.mark.slow
async def test_every_batch_undoes_to_the_exact_state_before() -> None:
    """Random batches of all four kinds, each taken back at once: the exact state
    before comes back, or the undo refuses and nothing changes."""
    rng = random.Random(_SEED)  # ruff: ignore[suspicious-non-cryptographic-random-usage] (a fixed seed)
    async with mcp_app() as client:
        w = await _world(client)
        await _house(w)
        fresh = count()
        rounds: Counter[str] = Counter()
        while rounds["taken back"] + rounds["refused"] < _RUNS:
            rounds[await _round(rng, w, fresh)] += 1
        print(f"undo_batch property: seed {_SEED}, {dict(rounds)}")
