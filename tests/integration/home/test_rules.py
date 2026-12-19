"""Rules the use cases hold: options under decisions, choosing and reopening, merging,
and what a choice or a blocking project means for the work that follows."""

from tests.integration.conftest import login_as_bob
from tests.integration.home._home import WHY, HomeApi, error_code, sync_token


async def test_option_must_sit_under_a_decision(home: HomeApi) -> None:
    project = await home.create("project", "Garden")
    task = await home.create("task", "Weed", project)

    for parent in (project, task):
        response = await home.post(
            "/items",
            {"type": "option", "title": "Gravel", "parent_id": parent, "why": "x"},
        )
        assert response.status_code == 422, response.text
        assert "under a decision" in response.json()["error"]["message"]

    moved = await home.post(
        f"/items/{task}/move", {"type": "option", "parent_id": project}
    )
    assert moved.status_code == 422, moved.text
    assert (await home.items())[task]["type"] == "task"


async def test_decided_decision_names_its_choice(home: HomeApi) -> None:
    project = await home.create("project", "Fence")
    with_options = await home.create("decision", "Which wood", project)
    await home.create("option", "Oak", with_options)
    in_words = await home.create("decision", "Who builds it", project)

    no_choice = await home.choose(with_options)
    no_outcome = await home.choose(in_words)
    by_update = await home.client.patch(
        f"/api/v1/home/items/{with_options}",
        json={"why": "Done deciding", "changes": {"status": "decided"}},
        auth=home.auth,
    )

    for response in (no_choice, no_outcome, by_update):
        assert response.status_code == 422, response.text
        assert error_code(response) == "VALIDATION_ERROR"
    items = await home.items()
    assert items[with_options]["status"] == items[in_words]["status"] == "open"

    worded = await home.post(
        f"/decisions/{in_words}/choose", {"outcome": "Bob builds it"}
    )
    assert worded.status_code == 200, worded.text
    decided = (await home.items())[in_words]
    assert (decided["status"], decided["outcome"]) == ("final", "Bob builds it")


async def test_choosing_turns_on_chosen_work_and_drops_the_rest(
    home: HomeApi,
) -> None:
    project = await home.create("project", "Path")
    decision = await home.create("decision", "Which surface", project)
    gravel = await home.create("option", "Gravel", decision)
    spread = await home.create("task", "Spread gravel", gravel)
    slabs = await home.create("option", "Slabs", decision)
    lay = await home.create("task", "Lay slabs", slabs)
    point = await home.create("task", "Point the joints", slabs)
    before = await home.items()
    assert before[spread]["state"] == before[lay]["state"] == "inactive"

    response = await home.choose(decision, gravel)

    assert response.status_code == 200, response.text
    items = await home.items()
    assert items[decision]["status"] == "final"
    assert items[gravel]["status"] == "decided"
    assert (items[spread]["status"], items[spread]["state"]) == ("open", "ready")
    assert items[slabs]["status"] == "dropped"
    assert items[lay]["status"] == items[point]["status"] == "dropped"
    whys = {
        c["why"]
        for record in (decision, gravel, slabs, lay, point)
        for c in await home.history(record)
        if c["field"] == "status"
    }
    assert whys == {"Testing the home records"}


async def test_pick_one_decision_refuses_two_options(home: HomeApi) -> None:
    project = await home.create("project", "Path")
    decision = await home.create("decision", "Which surface", project)
    gravel = await home.create("option", "Gravel", decision)
    slabs = await home.create("option", "Slabs", decision)

    response = await home.choose(decision, gravel, slabs)

    assert response.status_code == 422, response.text
    assert (await home.items())[decision]["status"] == "open"


async def test_decision_decided_by_both_waits_for_the_other_to_confirm(
    home: HomeApi,
) -> None:
    project = await home.create("project", "Path")
    decision = await home.create(
        "decision", "Which surface", project, decided_by="both"
    )
    gravel = await home.create("option", "Gravel", decision)

    await home.choose(decision, gravel)
    assert (await home.items())[decision]["status"] == "decided"
    own = await home.post(f"/decisions/{decision}/confirm", {})
    assert own.status_code == 422, own.text

    bob = await login_as_bob(home.client)
    confirmed = await home.client.post(
        f"/api/v1/home/decisions/{decision}/confirm",
        json={"why": "Agreed"},
        auth=bob,
    )
    assert confirmed.status_code == 200, confirmed.text
    assert (await home.items())[decision]["status"] == "final"


async def test_reopening_returns_unstarted_work_and_flags_started_work(
    home: HomeApi,
) -> None:
    project = await home.create("project", "Path")
    decision = await home.create("decision", "Which surface", project)
    gravel = await home.create("option", "Gravel", decision)
    spread = await home.create("task", "Spread gravel", gravel)
    slabs = await home.create("option", "Slabs", decision)
    lay = await home.create("task", "Lay slabs", slabs)
    dig = await home.create("task", "Dig out for slabs", slabs)
    await home.set_date(dig, "started", "2026-11-20")
    await home.set_date(spread, "started", "2026-11-25")
    assert (await home.choose(decision, gravel)).status_code == 200

    response = await home.post(f"/decisions/{decision}/reopen", {})

    assert response.status_code == 200, response.text
    items = await home.items()
    assert items[decision]["status"] == "open"
    assert items[gravel]["status"] == items[slabs]["status"] == "open"
    assert (items[lay]["status"], items[lay]["state"]) == ("open", "inactive")
    unchosen = "Work started under an option not chosen. Drop it, or reopen the choice?"
    assert items[lay]["flag"] is None
    assert items[dig]["status"] == "dropped"
    assert items[dig]["flag"] == unchosen
    assert (items[spread]["status"], items[spread]["state"]) == ("open", "inactive")
    assert items[spread]["flag"] == unchosen


async def _former_ids(home: HomeApi) -> dict[str, list[str]]:
    """Each item's former IDs, by title, from the sync export."""
    bearer = await sync_token(home)
    response = await home.client.get("/api/ext/v1/home/export", auth=bearer)
    assert response.status_code == 200, response.text
    return {i["title"]: i["former_ids"] for i in response.json()["items"]}


async def test_merging_moves_the_absorbed_ref_into_the_survivors_former_ids(
    home: HomeApi,
) -> None:
    project = await home.create("project", "Shed")
    absorbed = await home.create("task", "Paint shed", project)
    survivor = await home.create("task", "Paint shed and fence", project)
    absorbed_ref = await home.ref(absorbed)

    response = await home.post(f"/items/{absorbed}/merge", {"into_id": survivor})

    assert response.status_code == 200, response.text
    items = await home.items()
    assert items[absorbed]["status"] == "merged"
    assert items[absorbed]["merged_into_id"] == survivor
    assert (await _former_ids(home))["Paint shed and fence"] == [absorbed_ref]


async def test_merging_moves_the_absorbed_former_ids_too(home: HomeApi) -> None:
    project = await home.create("project", "Shed")
    first = await home.create("task", "Paint shed", project)
    second = await home.create("task", "Paint shed and fence", project)
    last = await home.create("task", "Paint everything", project)
    first_ref = await home.ref(first)
    second_ref = await home.ref(second)
    merged = await home.post(f"/items/{first}/merge", {"into_id": second})
    assert merged.status_code == 200, merged.text

    response = await home.post(f"/items/{second}/merge", {"into_id": last})

    assert response.status_code == 200, response.text
    formers = await _former_ids(home)
    assert formers["Paint everything"] == sorted([first_ref, second_ref])
    assert formers["Paint shed and fence"] == []


async def test_pick_any_lasting_and_stopgap_both_chosen(home: HomeApi) -> None:
    """Both options' work turns on, and the stopgap's last task waits on the lasting
    option's work."""
    project = await home.create("project", "Heating")
    decision = await home.create("decision", "How to heat", project, pick="any")
    lasting = await home.create("option", "Heat pump", decision)
    install = await home.create("task", "Install the heat pump", lasting)
    stopgap = await home.create("option", "Portable heaters", decision)
    buy = await home.create("task", "Buy heaters", stopgap)
    put_away = await home.create("task", "Put the heaters away", stopgap)
    assert (await home.add_blocker(put_away, install)).status_code == 201

    response = await home.choose(decision, lasting, stopgap)

    assert response.status_code == 200, response.text
    items = await home.items()
    assert items[lasting]["status"] == items[stopgap]["status"] == "decided"
    assert items[install]["state"] == "ready"
    assert items[buy]["state"] == "ready"
    assert items[put_away]["state"] == "blocked"
    assert items[put_away]["blocker_ids"] == [install]


async def test_task_blocked_by_a_project_starts_after_its_forecast_finish(
    home: HomeApi,
) -> None:
    plumbing = await home.create("project", "Plumbing")
    pipes = await home.create("task", "Move the pipes", plumbing)
    boiler = await home.create("task", "Fit the boiler", plumbing)
    await home.set_date(pipes, "finish", "2099-02-01")
    await home.set_date(boiler, "finish", "2099-03-01")
    kitchen = await home.create("project", "Kitchen")
    tiles = await home.create("task", "Tile the wall", kitchen)
    assert (await home.add_blocker(tiles, plumbing)).status_code == 201

    items = await home.items()

    assert items[plumbing]["forecast"] == "2099-03-01"
    assert items[tiles]["state"] == "blocked"
    assert items[tiles]["starts_after"] == "2099-03-01"


async def test_a_decider_is_a_person_both_or_none(home: HomeApi) -> None:
    """A decider by name, or on a task, is refused; an open decision with an unknown
    decider would show on neither person's first view."""
    project = await home.create("project", "Fence")
    for type_, decider in (("decision", "Alice"), ("task", home.alice_id)):
        response = await home.post(
            "/items",
            {
                "type": type_,
                "title": "Which wood",
                "parent_id": project,
                "fields": {
                    "decided_by": decider,
                    **(
                        {"owner_person_id": home.alice_id}
                        if type_ == "decision"
                        else {}
                    ),
                },
            },
        )
        assert response.status_code == 422, (type_, response.text)
    decision = await home.create("decision", "Which latch", project)
    for decider in ("nobody", home.bob_id, "both"):
        response = await home.client.patch(
            f"/api/v1/home/items/{decision}",
            json={"changes": {"decided_by": decider}, "why": WHY},
            auth=home.auth,
        )
        assert response.status_code == (422 if decider == "nobody" else 200), decider


async def test_a_write_naming_a_field_items_do_not_have_is_refused(
    home: HomeApi,
) -> None:
    project = await home.create("project", "Fence")
    task = await home.create("task", "Set posts", project)
    made = await home.post(
        "/items",
        {"type": "task", "title": "Hang rails", "parent_id": project,
         "fields": {"miss_cost": "a late fee"}},
    )  # fmt: skip
    changed = await home.client.patch(
        f"/api/v1/home/items/{task}",
        json={"why": WHY, "changes": {"notes": "Oak", "miss_cost": "a late fee"}},
        auth=home.auth,
    )
    for response, path in ((made, "fields"), (changed, "changes")):
        assert response.status_code == 422, response.text
        assert error_code(response) == "VALIDATION_ERROR"
        assert response.json()["error"]["message"] == (
            f"{path}.miss_cost: Extra inputs are not permitted"
        )
    items = await home.items()
    assert "Hang rails" not in {i["title"] for i in items.values()}
    assert not items[task]["notes"]
