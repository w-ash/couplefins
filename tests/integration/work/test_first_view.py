"""v1.17.5: the first view, as one person reads it."""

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
    decision = await work.create("decision", "Which shingles", roof)
    blocked = await work.create("task", "Order shingles", roof)
    await work.link(blocked, decision)
    await work.set_date(blocked, "start", "2027-02-01")
    await work.post(
        "/priority-lists", {"steps": [{"text": "Roof first", "item_ids": [roof]}]}
    )

    view = await work.get("")
    assert "ref" not in str(view)
    assert [s["text"] for s in view["steps"]] == ["Roof first"]
    assert [p["title"] for p in view["steps"][0]["projects"]] == ["Roof"]
    assert [d["title"] for d in view["decisions_due"]["lines"]] == ["Which shingles"]
    assert view["decisions_due"]["lines"][0]["when"] == "2027-02-01"
    mine = {line["title"]: line for line in view["mine"]["lines"]}
    assert "Clear the gutters" in mine
    assert mine["Clear the gutters"]["status_by"] == "Alice"
    assert mine["Clear the gutters"]["project_title"] == "Roof"
    assert "Order shingles" not in mine
    [waiting] = view["waiting"]["lines"]
    assert (waiting["title"], waiting["detail"], waiting["stale"]) == (
        "Wait for the quote",
        "A roofer",
        True,
    )
    [due] = view["firm_dues"]["lines"]
    assert (due["when"], due["detail"]) == ("2027-01-10", "A roofer · lose the slot")
    assert ready


async def test_bob_sees_his_own_list_first(work: WorkApi) -> None:
    from tests.integration.conftest import login_as_bob

    roof = await work.create("project", "Roof")
    await work.post(
        "/priority-lists", {"steps": [{"text": "Alice's step", "item_ids": [roof]}]}
    )
    bob = await login_as_bob(work.client)
    view = (await work.client.get("/api/v1/work", auth=bob)).json()
    assert [s["text"] for s in view["steps"]] == ["Alice's step"]
    await work.client.post(
        "/api/v1/work/priority-lists",
        json={"steps": [{"text": "Bob's step"}]},
        auth=bob,
    )
    assert [
        s["text"]
        for s in (await work.client.get("/api/v1/work", auth=bob)).json()["steps"]
    ] == ["Bob's step"]
    assert [s["text"] for s in (await work.get(""))["steps"]] == ["Alice's step"]


async def test_the_page_gets_every_line_of_a_long_section(work: WorkApi) -> None:
    roof = await work.create("project", "Roof")
    for n in range(7):
        await work.create("task", f"Job {n}", roof)

    view = await work.get("")
    assert len(view["mine"]["lines"]) == 7
    assert view["mine"]["more"] == 0
