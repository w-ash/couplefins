"""The Home page's Work entry: the first view's Needs you, counted, with its lead line."""

from tests.integration.conftest import login_as_bob
from tests.integration.home._home import HomeApi


async def test_summary_counts_needs_you_and_leads_with_its_first_line(
    home: HomeApi,
) -> None:
    roof = await home.create("project", "Roof")
    await home.create("task", "Clear the gutters", roof)
    late = await home.create("task", "Book the roofer", roof)
    await home.set_date(late, "finish", "2026-01-05")
    await home.create("task", "Paint the trim", roof, status="proposed")

    view = await home.get("")
    summary = await home.get("/summary")
    # A ready task with no date needs no one.
    assert summary["needs_you"] == len(view["needs_you"]) == 2
    assert summary["lead"] == view["needs_you"][0]
    assert summary["lead"]["title"] == "Book the roofer"


async def test_summary_with_nothing_for_the_reader(home: HomeApi) -> None:
    roof = await home.create("project", "Roof")
    await home.create("task", "Clear the gutters", roof)
    bob = await login_as_bob(home.client)
    summary = (await home.client.get("/api/v1/home/summary", auth=bob)).json()
    assert summary == {"needs_you": 0, "lead": None}
