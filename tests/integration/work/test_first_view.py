"""v1.17.5: the first view, as one person reads it."""

from tests.integration.conftest import login_as_bob
from tests.integration.work._work import WorkApi


async def test_first_view_sections(work: WorkApi) -> None:
    roof = await work.create("project", "Roof")
    firm = (await work.post("/parties", {"name": "A roofer", "kind": "firm"})).json()[
        "id"
    ]
    ready = await work.create("task", "Clear the gutters", roof)
    await work.create(
        "task",
        "Wait for the quote",
        roof,
        waiting_on_party_id=firm,
        asked_on="2026-11-01",
    )
    await work.create(
        "task", "Sign the contract", roof,
        firm_due="2027-01-10", firm_due_set_by_party_id=firm, miss_cost="lose the slot",
    )  # fmt: skip
    decision = await work.create(
        "decision", "Which shingles", roof, decided_by=work.alice_id
    )
    blocked = await work.create("task", "Order shingles", roof)
    await work.link(blocked, decision)
    await work.set_date(blocked, "start", "2027-02-01")

    view = await work.get("")
    assert "ref" not in str(view)
    # The ask to chase needs Alice, who asked; the rest of the work needs no one now.
    [chase] = view["needs_you"]
    assert (chase["title"], chase["meta"], chase["asked"]) == (
        "Wait for the quote",
        "Roof",
        None,
    )
    assert chase["flag"] == "Waits on A roofer, asked Nov 1. No answer yet: ask again?"
    assert chase["can_mark_done"] is True
    assert chase["status_note"] is None
    [decide] = view["to_decide"]
    assert decide["title"] == "Which shingles"
    assert decide["meta"] == "Roof · Decide by Feb 1, 2027 · 1 task waits on it"
    # Shown once: the ask is in Needs you, so not in Waiting on others.
    assert view["waiting"] == []
    [due] = view["firm_dues"]
    assert due["meta"] == (
        "Roof · Due Jan 10, 2027, set by A roofer; a miss costs lose the slot"
    )
    [group] = view["projects"]
    assert [p["title"] for p in group["projects"]] == ["Roof"]
    assert view["none_recorded"] is None
    assert ready


async def test_a_new_project_shows_with_no_priority_list(work: WorkApi) -> None:
    await work.create("project", "Paint the porch")
    view = await work.get("")
    assert view["priority_list"] is None
    [group] = view["projects"]
    assert group["heading"] is None
    [porch] = group["projects"]
    assert (porch["title"], porch["total"], porch["progress"]) == (
        "Paint the porch",
        0,
        None,
    )
    assert view["none_recorded"] == (
        "None recorded: work for you, decisions for you, waits on others, firm dues."
    )


async def test_the_readers_list_orders_the_projects(work: WorkApi) -> None:
    roof = await work.create("project", "Roof")
    await work.create("project", "Porch")
    await work.post(
        "/priority-lists", {"steps": [{"text": "Alice's step", "item_ids": [roof]}]}
    )
    bob = await login_as_bob(work.client)
    view = (await work.client.get("/api/v1/work", auth=bob)).json()
    assert [
        (g["heading"], [p["title"] for p in g["projects"]]) for g in view["projects"]
    ] == [
        ("Alice's step", ["Roof"]),
        ("Other projects", ["Porch"]),
    ]
    await work.client.post(
        "/api/v1/work/priority-lists",
        json={"steps": [{"text": "Bob's step"}]},
        auth=bob,
    )
    view = (await work.client.get("/api/v1/work", auth=bob)).json()
    assert [g["heading"] for g in view["projects"]] == ["Bob's step", "Other projects"]
    assert [g["heading"] for g in (await work.get(""))["projects"]] == [
        "Alice's step",
        "Other projects",
    ]


async def test_the_page_gets_every_line_of_a_long_section(work: WorkApi) -> None:
    roof = await work.create("project", "Roof")
    for n in range(7):
        job = await work.create("task", f"Job {n}", roof)
        await work.set_date(job, "finish", "2026-01-05")
    assert len((await work.get(""))["needs_you"]) == 7


async def test_done_from_the_work_page_and_undo(work: WorkApi) -> None:
    roof = await work.create("project", "Roof")
    task = await work.create("task", "Clear the gutters", roof)
    await work.client.patch(
        f"/api/v1/work/items/{task}",
        json={
            "changes": {"status": "done"},
            "expect": {"status": "open"},
            "why": "Done",
        },
        auth=work.auth,
    )
    undone = await work.post(f"/items/{task}/undo-done", {})
    assert undone.json() == {"status": "open", "reopened": True}
    assert (await work.items())[task]["status"] == "open"
    status = [c for c in await work.history(task) if c["field"] == "status"]
    done = next(c for c in status if c["new_value"] == "done")
    undo = next(c for c in status if c["reverses_change_id"] == done["id"])
    assert (done["state"], undo["new_value"]) == ("undone", "open")


async def test_undo_after_a_change_since_still_reopens(work: WorkApi) -> None:
    roof = await work.create("project", "Roof")
    task = await work.create("task", "Clear the gutters", roof)
    await work.client.patch(
        f"/api/v1/work/items/{task}",
        json={"changes": {"status": "done"}, "why": "Done"},
        auth=work.auth,
    )
    await work.client.patch(
        f"/api/v1/work/items/{task}",
        json={"changes": {"notes": "Both sides"}, "why": "Noted"},
        auth=work.auth,
    )
    assert (await work.post(f"/items/{task}/undo-done", {})).json() == {
        "status": "open",
        "reopened": True,
    }
    item = (await work.items())[task]
    assert (item["status"], item["notes"]) == ("open", "Both sides")


async def test_undo_of_a_done_no_longer_done_changes_nothing(work: WorkApi) -> None:
    roof = await work.create("project", "Roof")
    task = await work.create("task", "Clear the gutters", roof)
    for status in ("done", "dropped"):
        await work.client.patch(
            f"/api/v1/work/items/{task}",
            json={"changes": {"status": status}, "why": status},
            auth=work.auth,
        )
    before = await work.history(task)
    undone = await work.post(f"/items/{task}/undo-done", {})
    assert undone.json() == {"status": "dropped", "reopened": False}
    assert await work.history(task) == before
