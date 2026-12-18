"""v1.17.5: the first view, as one person reads it."""

from tests.integration.home._home import HomeApi


async def test_first_view_sections(home: HomeApi) -> None:
    roof = await home.create("project", "Roof")
    firm = (await home.post("/parties", {"name": "A roofer", "kind": "firm"})).json()[
        "id"
    ]
    ready = await home.create("task", "Clear the gutters", roof)
    await home.create(
        "task",
        "Wait for the quote",
        roof,
        waiting_on_party_id=firm,
        asked_on="2026-11-01",
    )
    await home.create(
        "task", "Sign the contract", roof,
        firm_due="2027-01-10", firm_due_set_by_party_id=firm, miss_cost="lose the slot",
    )  # fmt: skip
    decision = await home.create(
        "decision", "Which shingles", roof, decided_by=home.alice_id
    )
    blocked = await home.create("task", "Order shingles", roof)
    await home.add_blocker(blocked, decision)
    await home.set_date(blocked, "start", "2027-02-01")

    view = await home.get("")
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
    assert [p["title"] for p in view["projects"]] == ["Roof"]
    assert view["none_recorded"] is None
    assert ready


async def test_a_new_project_shows_on_the_first_view(home: HomeApi) -> None:
    await home.create("project", "Paint the porch")
    view = await home.get("")
    [porch] = view["projects"]
    assert (porch["title"], porch["total"], porch["progress"]) == (
        "Paint the porch",
        0,
        None,
    )
    assert view["none_recorded"] == (
        "None recorded: work for you, decisions for you, waits on others, firm dues."
    )


async def test_priority_orders_the_projects(home: HomeApi) -> None:
    await home.create("project", "Porch")
    await home.create("project", "Roof", priority="must")
    assert [p["title"] for p in (await home.get(""))["projects"]] == ["Roof", "Porch"]


async def test_the_page_gets_every_line_of_a_long_section(home: HomeApi) -> None:
    roof = await home.create("project", "Roof")
    for n in range(7):
        job = await home.create("task", f"Job {n}", roof)
        await home.set_date(job, "finish", "2026-01-05")
    assert len((await home.get(""))["needs_you"]) == 7


async def test_done_from_the_home_page_and_undo(home: HomeApi) -> None:
    roof = await home.create("project", "Roof")
    task = await home.create("task", "Clear the gutters", roof)
    await home.client.patch(
        f"/api/v1/home/items/{task}",
        json={
            "changes": {"status": "done"},
            "expect": {"status": "open"},
            "why": "Done",
        },
        auth=home.auth,
    )
    undone = await home.post(f"/items/{task}/undo-done", {})
    assert undone.json() == {"status": "open", "reopened": True}
    assert (await home.items())[task]["status"] == "open"
    status = [c for c in await home.history(task) if c["field"] == "status"]
    done = next(c for c in status if c["new_value"] == "done")
    undo = next(c for c in status if c["reverses_change_id"] == done["id"])
    assert (done["state"], undo["new_value"]) == ("undone", "open")


async def test_undo_after_a_change_since_still_reopens(home: HomeApi) -> None:
    roof = await home.create("project", "Roof")
    task = await home.create("task", "Clear the gutters", roof)
    await home.client.patch(
        f"/api/v1/home/items/{task}",
        json={"changes": {"status": "done"}, "why": "Done"},
        auth=home.auth,
    )
    await home.client.patch(
        f"/api/v1/home/items/{task}",
        json={"changes": {"notes": "Both sides"}, "why": "Noted"},
        auth=home.auth,
    )
    assert (await home.post(f"/items/{task}/undo-done", {})).json() == {
        "status": "open",
        "reopened": True,
    }
    item = (await home.items())[task]
    assert (item["status"], item["notes"]) == ("open", "Both sides")


async def test_undo_of_a_done_no_longer_done_changes_nothing(home: HomeApi) -> None:
    roof = await home.create("project", "Roof")
    task = await home.create("task", "Clear the gutters", roof)
    for status in ("done", "dropped"):
        await home.client.patch(
            f"/api/v1/home/items/{task}",
            json={"changes": {"status": status}, "why": status},
            auth=home.auth,
        )
    before = await home.history(task)
    undone = await home.post(f"/items/{task}/undo-done", {})
    assert undone.json() == {"status": "dropped", "reopened": False}
    assert await home.history(task) == before
