"""Computed states as ``/api/v1/home/all`` serves them."""

from datetime import UTC, datetime, timedelta

from tests.integration.home._home import HomeApi


def _days(n: int) -> str:
    return (datetime.now(UTC).date() + timedelta(days=n)).isoformat()


async def test_passed_date_not_confirmed_shows_not_confirmed(home: HomeApi) -> None:
    project = await home.create("project", "Fence")
    stale = await home.create("task", "Paint the fence", project)
    fresh = await home.create("task", "Buy paint", project)
    await home.set_date(stale, "start", _days(-3), confirmed_on=_days(-10))
    await home.set_date(fresh, "start", _days(-3), confirmed_on=_days(-1))

    items = await home.items()

    assert items[stale]["flag"].startswith("Start date ")
    assert items[stale]["flag"].endswith(" passed. Still on? New date?")
    assert items[fresh]["flag"] is None


async def test_project_with_undated_open_tasks_is_not_known(home: HomeApi) -> None:
    project = await home.create("project", "Shed")
    dated = await home.create("task", "Order timber", project)
    await home.set_date(dated, "finish", _days(30))
    await home.create("task", "Build the frame", project)
    await home.create("task", "Felt the roof", project)
    done = await home.create("task", "Clear the site", project)
    await home.client.patch(
        f"/api/v1/home/items/{done}",
        json={"why": "Cleared", "changes": {"status": "done"}},
        auth=home.auth,
    )

    view = (await home.items())[project]

    assert view["health"] == "not_known"
    assert view["undated"] == 2
    assert view["forecast"] == _days(30)


async def test_project_with_every_open_task_dated_is_on_track(home: HomeApi) -> None:
    project = await home.create("project", "Shed", target=_days(60))
    task = await home.create("task", "Order timber", project)
    await home.set_date(task, "finish", _days(30))

    view = (await home.items())[project]

    assert (view["health"], view["undated"]) == ("on_track", 0)


async def test_the_read_serves_whether_each_item_is_resolved(home: HomeApi) -> None:
    project = await home.create("project", "Path")
    task = await home.create("task", "Edge the path", project)
    idea = await home.create("task", "Light the path", project, status="proposed")
    decision = await home.create("decision", "Which surface", project)
    gravel = await home.create("option", "Gravel", decision)
    slabs = await home.create("option", "Slabs", decision)
    open_choice = await home.create("decision", "Which edging", project)
    pending = await home.create("option", "Brick", open_choice)
    assert (await home.choose(decision, gravel)).status_code == 200

    items = await home.items()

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
