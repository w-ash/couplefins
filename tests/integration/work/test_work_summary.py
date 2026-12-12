"""The Home page's Work entry: the first view's Needs you, counted, with its lead line."""

from tests.integration.conftest import login_as_bob
from tests.integration.work._work import WorkApi


async def test_summary_counts_needs_you_and_leads_with_its_first_line(
    work: WorkApi,
) -> None:
    roof = await work.create("project", "Roof")
    await work.create("task", "Clear the gutters", roof)
    late = await work.create("task", "Book the roofer", roof)
    await work.set_date(late, "finish", "2026-01-05")
    await work.create("task", "Paint the trim", roof, status="proposed")

    view = await work.get("")
    summary = await work.get("/summary")
    # A ready task with no date needs no one.
    assert summary["needs_you"] == len(view["needs_you"]) == 2
    assert summary["lead"] == view["needs_you"][0]
    assert summary["lead"]["title"] == "Book the roofer"


async def test_summary_with_nothing_for_the_reader(work: WorkApi) -> None:
    roof = await work.create("project", "Roof")
    await work.create("task", "Clear the gutters", roof)
    bob = await login_as_bob(work.client)
    summary = (await work.client.get("/api/v1/work/summary", auth=bob)).json()
    assert summary == {"needs_you": 0, "lead": None}
