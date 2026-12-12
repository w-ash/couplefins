"""The needs rule, read four ways: the first view's Needs you, the Home count, the
notice's Needs you, and the phone list agree for each person."""

from datetime import timedelta
from typing import Any
from uuid import uuid4

from src.application.use_cases._shared.household_clock import household_date
from src.domain.work_status import day_text
from tests.integration.api._tokens import Bearer
from tests.integration.conftest import login_as_bob
from tests.integration.work._work import WHY, WorkApi, sync_token

EXT = "/api/ext/v1/tracker"


async def _party(work: WorkApi, name: str, kind: str, **fields: str) -> str:
    response = await work.post(
        "/parties", {"name": name, "kind": kind, "fields": fields}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _seed(work: WorkApi) -> dict[str, str]:
    """Alice's kitchen and Bob's garden, with work that needs each of them, work that
    needs no one, and an ask each of them made. Return the items' ids by title."""
    today = household_date()

    def day(days: int) -> str:
        return (today + timedelta(days=days)).isoformat()

    alice = await _party(work, "Alice", "person", person_id=work.alice_id)
    oak = await _party(work, "Oak Fence Co", "firm")
    ace = await _party(work, "Ace Roofing", "firm")
    city = await _party(work, "City office", "agency")
    kitchen = await work.create("project", "Kitchen")
    garden = await work.create("project", "Garden", owner_person_id=work.bob_id)
    tiles = await work.create("task", "Order tiles", kitchen)
    await work.set_date(tiles, "finish", day(5))
    sink = await work.create(
        "task", "Fit the sink", kitchen, doer_party_id=ace,
        waiting_on_party_id=ace, asked_on=day(-3),
        firm_due=day(-7), firm_due_set_by_party_id=ace, miss_cost="a fee",
    )  # fmt: skip
    assert (await work.link(sink, tiles)).status_code == 201
    await work.create("task", "Paint the walls", kitchen)
    beds = await work.create("task", "Dig the beds", garden, doer_party_id=alice)
    await work.set_date(beds, "start", day(3))
    await work.create(
        "task", "Fence quote", garden, waiting_on_party_id=oak, asked_on=day(-63)
    )
    mow = await work.create("task", "Mow", garden)
    await work.set_date(mow, "started", day(-2))
    await work.set_date(mow, "finish", day(60))
    bob = await login_as_bob(work.client)
    permit = await work.client.post(
        "/api/v1/work/items",
        json={
            "why": WHY,
            "type": "task",
            "title": "Shed permit",
            "parent_id": kitchen,
            "status": "open",
            "fields": {"waiting_on_party_id": city, "asked_on": day(-30)},
        },
        auth=bob,
    )
    assert permit.status_code == 201, permit.text
    return {"Fit the sink": sink, "Dig the beds": beds, "Order tiles": tiles}


async def _four_ways(
    work: WorkApi, bearer: Bearer, person: str, auth: Any
) -> tuple[list[str], int, list[str], list[str]]:
    """Needs you on the page, the Home count, the notice's Needs you, and the phone
    list's texts, for one person."""
    view = (await work.client.get("/api/v1/work", auth=auth)).json()
    summary = (await work.client.get("/api/v1/work/summary", auth=auth)).json()
    notices = (await work.client.get(f"{EXT}/notices", auth=bearer)).json()
    notice = next(n for n in notices["notices"] if n["person_id"] == person)
    section = next(
        (s["lines"] for s in notice["sections"] if s["heading"] == "Needs you"), []
    )
    return (
        [line["title"] for line in view["needs_you"]],
        summary["needs_you"],
        section,
        [r["text"] for r in notice["reminders"]],
    )


async def test_needs_you_the_home_count_the_notice_and_reminders_agree(
    work: WorkApi,
) -> None:
    await _seed(work)
    today = household_date()

    def day(days: int) -> str:
        return day_text(today + timedelta(days=days), today)

    bearer = await sync_token(work)
    bob = await login_as_bob(work.client)
    alice = await _four_ways(work, bearer, work.alice_id, work.auth)
    assert alice == (
        ["Fit the sink", "Fence quote", "Dig the beds", "Order tiles"],
        4,
        [
            f"Fit the sink · Kitchen · Due {day(-7)} · After: Order tiles · "
            f"Waits on Ace Roofing, asked {day(-3)} · "
            f"Firm due {day(-7)} passed. Done, or what now?",
            f"Fence quote · Garden · Waits on Oak Fence Co, asked {day(-63)}. "
            "No answer yet: ask again?",
            f"Dig the beds · Garden · Starts {day(3)}",
            "and 1 more",
        ],
        # Alice asked for the fence quote but neither owns nor does it: no tick.
        ["Fit the sink", "Dig the beds", "Order tiles"],
    )
    assert await _four_ways(work, bearer, work.bob_id, bob) == (
        ["Shed permit", "Dig the beds"],
        2,
        [
            f"Shed permit · Kitchen · Waits on City office, asked {day(-30)}. "
            "No answer yet: ask again?",
            f"Dig the beds · Garden · Starts {day(3)}",
        ],
        ["Dig the beds"],
    )


async def test_a_late_item_keeps_what_it_waits_on_in_the_open_items(
    work: WorkApi,
) -> None:
    ids = await _seed(work)
    bearer = await sync_token(work)
    work.client.cookies.clear()
    items = (await work.client.get(f"{EXT}/open-items", auth=bearer)).json()["items"]
    sink = next(i for i in items if i["title"] == "Fit the sink")
    assert (sink["state"], sink["flags"]) == ("late", ["firm_due_passed"])
    assert [b["name"] for b in sink["blocked_by"]] == ["Order tiles"]
    assert sink["waiting_on"]["name"] == "Ace Roofing"
    assert ids


async def test_the_owner_ticks_a_contractors_task_and_the_other_is_refused(
    work: WorkApi,
) -> None:
    ids = await _seed(work)
    bearer = await sync_token(work)
    ref = await work.ref(ids["Fit the sink"])
    work.client.cookies.clear()

    async def tick(person: str) -> int:
        response = await work.client.post(
            f"{EXT}/items/{ref}/done",
            json={
                "person_id": person,
                "event_id": str(uuid4()),
                "at": "2026-12-10T09:00:00Z",
            },
            auth=bearer,
        )
        return response.status_code

    assert await tick(work.bob_id) == 403
    assert await tick(work.alice_id) == 200
