"""Rules the use cases hold: options under decisions, choosing and reopening, merging,
and what a choice or a blocking project means for the work that follows."""

from tests.integration.conftest import login_as_bob
from tests.integration.work._work import (
    WHY,
    WorkApi,
    error_code,
    importer_token,
    read_checks,
    send_import,
)


async def test_option_must_sit_under_a_decision(work: WorkApi) -> None:
    project = await work.create("project", "Garden")
    task = await work.create("task", "Weed", project)

    for parent in (project, task):
        response = await work.post(
            "/items",
            {"type": "option", "title": "Gravel", "parent_id": parent, "why": "x"},
        )
        assert response.status_code == 422, response.text
        assert "under a decision" in response.json()["error"]["message"]

    moved = await work.post(
        f"/items/{task}/move", {"type": "option", "parent_id": project}
    )
    assert moved.status_code == 422, moved.text
    assert (await work.items())[task]["type"] == "task"


async def test_decided_decision_names_its_choice(work: WorkApi) -> None:
    project = await work.create("project", "Fence")
    with_options = await work.create("decision", "Which wood", project)
    await work.create("option", "Oak", with_options)
    in_words = await work.create("decision", "Who builds it", project)

    no_choice = await work.choose(with_options)
    no_outcome = await work.choose(in_words)
    by_update = await work.client.patch(
        f"/api/v1/work/items/{with_options}",
        json={"why": "Done deciding", "changes": {"status": "decided"}},
        auth=work.auth,
    )

    for response in (no_choice, no_outcome, by_update):
        assert response.status_code == 422, response.text
        assert error_code(response) == "VALIDATION_ERROR"
    items = await work.items()
    assert items[with_options]["status"] == items[in_words]["status"] == "open"

    worded = await work.post(
        f"/decisions/{in_words}/choose", {"outcome": "Bob builds it"}
    )
    assert worded.status_code == 200, worded.text
    decided = (await work.items())[in_words]
    assert (decided["status"], decided["outcome"]) == ("final", "Bob builds it")


async def test_imported_decided_decision_without_a_choice_is_refused(
    work: WorkApi,
) -> None:
    bearer = await importer_token(work)
    response = await send_import(
        work.client,
        bearer,
        {
            "items": [
                {
                    "key": "J1",
                    "type": "project",
                    "title": "Fence",
                    "status": "proposed",
                },
                {
                    "key": "D1",
                    "type": "decision",
                    "title": "Which wood",
                    "status": "decided",
                    "parent": "J1",
                    "owner_person_id": work.alice_id,
                },
            ]
        },
    )
    assert response.status_code == 422, response.text
    assert "names its choice" in response.json()["error"]["message"]


async def test_choosing_turns_on_chosen_work_and_drops_the_rest(
    work: WorkApi,
) -> None:
    project = await work.create("project", "Path")
    decision = await work.create("decision", "Which surface", project)
    gravel = await work.create("option", "Gravel", decision)
    spread = await work.create("task", "Spread gravel", gravel)
    slabs = await work.create("option", "Slabs", decision)
    lay = await work.create("task", "Lay slabs", slabs)
    point = await work.create("task", "Point the joints", slabs)
    before = await work.items()
    assert before[spread]["state"] == before[lay]["state"] == "inactive"

    response = await work.choose(decision, gravel)

    assert response.status_code == 200, response.text
    items = await work.items()
    assert items[decision]["status"] == "final"
    assert items[gravel]["status"] == "decided"
    assert (items[spread]["status"], items[spread]["state"]) == ("open", "ready")
    assert items[slabs]["status"] == "dropped"
    assert items[lay]["status"] == items[point]["status"] == "dropped"
    whys = {
        c["why"]
        for record in (decision, gravel, slabs, lay, point)
        for c in await work.history(record)
        if c["field"] == "status"
    }
    assert whys == {"Testing the tracker"}


async def test_pick_one_decision_refuses_two_options(work: WorkApi) -> None:
    project = await work.create("project", "Path")
    decision = await work.create("decision", "Which surface", project)
    gravel = await work.create("option", "Gravel", decision)
    slabs = await work.create("option", "Slabs", decision)

    response = await work.choose(decision, gravel, slabs)

    assert response.status_code == 422, response.text
    assert (await work.items())[decision]["status"] == "open"


async def test_decision_decided_by_both_waits_for_the_other_to_confirm(
    work: WorkApi,
) -> None:
    project = await work.create("project", "Path")
    decision = await work.create(
        "decision", "Which surface", project, decided_by="both"
    )
    gravel = await work.create("option", "Gravel", decision)

    await work.choose(decision, gravel)
    assert (await work.items())[decision]["status"] == "decided"
    own = await work.post(f"/decisions/{decision}/confirm", {})
    assert own.status_code == 422, own.text

    bob = await login_as_bob(work.client)
    confirmed = await work.client.post(
        f"/api/v1/work/decisions/{decision}/confirm",
        json={"why": "Agreed"},
        auth=bob,
    )
    assert confirmed.status_code == 200, confirmed.text
    assert (await work.items())[decision]["status"] == "final"


async def test_reopening_returns_unstarted_work_and_flags_started_work(
    work: WorkApi,
) -> None:
    project = await work.create("project", "Path")
    decision = await work.create("decision", "Which surface", project)
    gravel = await work.create("option", "Gravel", decision)
    spread = await work.create("task", "Spread gravel", gravel)
    slabs = await work.create("option", "Slabs", decision)
    lay = await work.create("task", "Lay slabs", slabs)
    dig = await work.create("task", "Dig out for slabs", slabs)
    await work.set_date(dig, "started", "2026-11-20")
    await work.set_date(spread, "started", "2026-11-25")
    assert (await work.choose(decision, gravel)).status_code == 200

    response = await work.post(f"/decisions/{decision}/reopen", {})

    assert response.status_code == 200, response.text
    items = await work.items()
    assert items[decision]["status"] == "open"
    assert items[gravel]["status"] == items[slabs]["status"] == "open"
    assert (items[lay]["status"], items[lay]["state"]) == ("open", "inactive")
    unchosen = "Work started under an option not chosen. Drop it, or reopen the choice?"
    assert items[lay]["flag"] is None
    assert items[dig]["status"] == "dropped"
    assert items[dig]["flag"] == unchosen
    assert (items[spread]["status"], items[spread]["state"]) == ("open", "inactive")
    assert items[spread]["flag"] == unchosen


async def test_merging_moves_the_absorbed_ref_into_the_survivors_former_ids(
    work: WorkApi,
) -> None:
    project = await work.create("project", "Shed")
    absorbed = await work.create("task", "Paint shed", project)
    survivor = await work.create("task", "Paint shed and fence", project)
    absorbed_ref = await work.ref(absorbed)
    survivor_ref = await work.ref(survivor)

    response = await work.post(f"/items/{absorbed}/merge", {"into_id": survivor})

    assert response.status_code == 200, response.text
    items = await work.items()
    assert items[absorbed]["status"] == "merged"
    assert items[absorbed]["merged_into_id"] == survivor
    bearer = await importer_token(work)
    checks = await read_checks(work.client, bearer)
    assert checks["former_ids"] == {absorbed_ref: survivor_ref}


async def test_merging_moves_the_absorbed_former_ids_too(work: WorkApi) -> None:
    bearer = await importer_token(work)
    imported = await send_import(
        work.client,
        bearer,
        {
            "items": [
                {
                    "key": "J1",
                    "type": "project",
                    "title": "Shed",
                    "status": "open",
                    "owner_person_id": work.alice_id,
                },
                {
                    "key": "T1",
                    "type": "task",
                    "title": "Paint shed",
                    "status": "open",
                    "parent": "J1",
                    "former_ids": ["OLD-7"],
                },
                {
                    "key": "T2",
                    "type": "task",
                    "title": "Paint shed and fence",
                    "status": "open",
                    "parent": "J1",
                },
            ]
        },
    )
    assert imported.status_code == 200, imported.text
    refs = imported.json()["refs"]
    by_title = {i["title"]: i["id"] for i in (await work.items()).values()}

    response = await work.post(
        f"/items/{by_title['Paint shed']}/merge",
        {"into_id": by_title["Paint shed and fence"]},
    )

    assert response.status_code == 200, response.text
    checks = await read_checks(work.client, bearer)
    assert checks["former_ids"] == {"OLD-7": refs["T2"], refs["T1"]: refs["T2"]}


async def test_pick_any_lasting_and_stopgap_both_chosen(work: WorkApi) -> None:
    """Both options' work turns on, and the stopgap's last task waits on the lasting
    option's work."""
    project = await work.create("project", "Heating")
    decision = await work.create("decision", "How to heat", project, pick="any")
    lasting = await work.create("option", "Heat pump", decision)
    install = await work.create("task", "Install the heat pump", lasting)
    stopgap = await work.create("option", "Portable heaters", decision)
    buy = await work.create("task", "Buy heaters", stopgap)
    put_away = await work.create("task", "Put the heaters away", stopgap)
    assert (await work.link(put_away, install)).status_code == 201

    response = await work.choose(decision, lasting, stopgap)

    assert response.status_code == 200, response.text
    items = await work.items()
    assert items[lasting]["status"] == items[stopgap]["status"] == "decided"
    assert items[install]["state"] == "ready"
    assert items[buy]["state"] == "ready"
    assert items[put_away]["state"] == "blocked"
    assert items[put_away]["blocker_ids"] == [install]


async def test_task_blocked_by_a_project_starts_after_its_forecast_finish(
    work: WorkApi,
) -> None:
    plumbing = await work.create("project", "Plumbing")
    pipes = await work.create("task", "Move the pipes", plumbing)
    boiler = await work.create("task", "Fit the boiler", plumbing)
    await work.set_date(pipes, "finish", "2099-02-01")
    await work.set_date(boiler, "finish", "2099-03-01")
    kitchen = await work.create("project", "Kitchen")
    tiles = await work.create("task", "Tile the wall", kitchen)
    assert (await work.link(tiles, plumbing)).status_code == 201

    items = await work.items()

    assert items[plumbing]["forecast"] == "2099-03-01"
    assert items[tiles]["state"] == "blocked"
    assert items[tiles]["starts_after"] == "2099-03-01"


async def test_a_decider_is_a_person_both_or_none(work: WorkApi) -> None:
    """A decider by name, or on a task, is refused on every path; an open decision
    with an unknown decider would show on neither person's first view."""
    project = await work.create("project", "Fence")
    for type_, decider in (("decision", "Alice"), ("task", work.alice_id)):
        response = await work.post(
            "/items",
            {
                "type": type_,
                "title": "Which wood",
                "parent_id": project,
                "fields": {
                    "decided_by": decider,
                    **(
                        {"owner_person_id": work.alice_id}
                        if type_ == "decision"
                        else {}
                    ),
                },
            },
        )
        assert response.status_code == 422, (type_, response.text)
    decision = await work.create("decision", "Which latch", project)
    for decider in ("nobody", work.bob_id, "both"):
        response = await work.client.patch(
            f"/api/v1/work/items/{decision}",
            json={"changes": {"decided_by": decider}, "why": WHY},
            auth=work.auth,
        )
        assert response.status_code == (422 if decider == "nobody" else 200), decider
    bearer = await importer_token(work)
    imported = await send_import(
        work.client,
        bearer,
        {
            "items": [
                {"key": "J1", "type": "project", "title": "Deck", "status": "open",
                 "owner_person_id": work.alice_id},
                {"key": "D1", "type": "decision", "title": "Boards", "status": "decided",
                 "parent": "J1", "owner_person_id": work.alice_id, "outcome": "cedar",
                 "decided_by": "Alice"},
            ]
        },
    )  # fmt: skip
    assert imported.status_code == 422, imported.text
    assert "decider" in imported.json()["error"]["message"]
