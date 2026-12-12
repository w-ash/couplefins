"""Computed states as ``/api/v1/work/tracker`` serves them."""

from datetime import UTC, datetime, timedelta

from tests.integration.work._work import WorkApi


def _days(n: int) -> str:
    return (datetime.now(UTC).date() + timedelta(days=n)).isoformat()


async def test_passed_date_not_confirmed_shows_not_confirmed(work: WorkApi) -> None:
    project = await work.create("project", "Fence")
    stale = await work.create("task", "Paint the fence", project)
    fresh = await work.create("task", "Buy paint", project)
    await work.set_date(stale, "start", _days(-3), confirmed_on=_days(-10))
    await work.set_date(fresh, "start", _days(-3), confirmed_on=_days(-1))

    items = await work.items()

    assert items[stale]["flag"].startswith("Start date ")
    assert items[stale]["flag"].endswith(" passed. Still on? New date?")
    assert items[fresh]["flag"] is None


async def test_project_with_undated_open_tasks_is_not_known(work: WorkApi) -> None:
    project = await work.create("project", "Shed")
    dated = await work.create("task", "Order timber", project)
    await work.set_date(dated, "finish", _days(30))
    await work.create("task", "Build the frame", project)
    await work.create("task", "Felt the roof", project)
    done = await work.create("task", "Clear the site", project)
    await work.client.patch(
        f"/api/v1/work/items/{done}",
        json={"why": "Cleared", "changes": {"status": "done"}},
        auth=work.auth,
    )

    view = (await work.items())[project]

    assert view["health"] == "not_known"
    assert view["undated"] == 2
    assert view["forecast"] == _days(30)


async def test_project_with_every_open_task_dated_is_on_track(work: WorkApi) -> None:
    project = await work.create("project", "Shed", target=_days(60))
    task = await work.create("task", "Order timber", project)
    await work.set_date(task, "finish", _days(30))

    view = (await work.items())[project]

    assert (view["health"], view["undated"]) == ("on_track", 0)


async def test_the_read_serves_whether_each_item_is_resolved(work: WorkApi) -> None:
    project = await work.create("project", "Path")
    task = await work.create("task", "Edge the path", project)
    idea = await work.create("task", "Light the path", project, status="proposed")
    decision = await work.create("decision", "Which surface", project)
    gravel = await work.create("option", "Gravel", decision)
    slabs = await work.create("option", "Slabs", decision)
    open_choice = await work.create("decision", "Which edging", project)
    pending = await work.create("option", "Brick", open_choice)
    assert (await work.choose(decision, gravel)).status_code == 200

    items = await work.items()

    assert {i: items[i]["resolved"] for i in items} == {
        project: False,
        task: False,
        idea: False,
        decision: True,
        gravel: True,
        slabs: True,
        open_choice: False,
        pending: False,
    }
