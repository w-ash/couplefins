"""The needs rule, read four ways: the first view's Needs you, the Home count, the
notice's Needs you, and the phone list agree for each person."""

from datetime import timedelta
from typing import Any
from uuid import uuid4

from src.application.use_cases._shared.household_clock import household_date
from src.domain.home_status import day_text
from tests.integration.api._tokens import Bearer
from tests.integration.conftest import login_as_bob
from tests.integration.home._home import WHY, HomeApi, sync_token

EXT = "/api/ext/v1"


async def _party(home: HomeApi, name: str, kind: str, **fields: str) -> str:
    response = await home.post(
        "/parties", {"name": name, "kind": kind, "fields": fields}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _seed(home: HomeApi) -> dict[str, str]:
    """Alice's kitchen and Bob's garden, with work that needs each of them, work that
    needs no one, and an ask each of them made. Return the items' ids by title."""
    today = household_date()

    def day(days: int) -> str:
        return (today + timedelta(days=days)).isoformat()

    alice = await _party(home, "Alice", "person", person_id=home.alice_id)
    oak = await _party(home, "Oak Fence Co", "firm")
    ace = await _party(home, "Ace Roofing", "firm")
    city = await _party(home, "City office", "agency")
    kitchen = await home.create("project", "Kitchen")
    garden = await home.create("project", "Garden", owner_person_id=home.bob_id)
    tiles = await home.create("task", "Order tiles", kitchen)
    await home.set_date(tiles, "finish", day(5))
    sink = await home.create(
        "task", "Fit the sink", kitchen, doer_party_id=ace,
        waiting_on_party_id=ace, asked_on=day(-3),
        firm_due=day(-7), firm_due_set_by_party_id=ace, miss_cost="a fee",
    )  # fmt: skip
    assert (await home.add_blocker(sink, tiles)).status_code == 201
    await home.create("task", "Paint the walls", kitchen)
    beds = await home.create("task", "Dig the beds", garden, doer_party_id=alice)
    await home.set_date(beds, "start", day(3))
    await home.create(
        "task", "Fence quote", garden, waiting_on_party_id=oak, asked_on=day(-63)
    )
    mow = await home.create("task", "Mow", garden)
    await home.set_date(mow, "started", day(-2))
    await home.set_date(mow, "finish", day(60))
    bob = await login_as_bob(home.client)
    permit = await home.client.post(
        "/api/v1/home/items",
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
    home: HomeApi, bearer: Bearer, person: str, auth: Any
) -> tuple[list[str], int, list[str], list[str]]:
    """Needs you on the page, the Home count, the notice's Needs you, and the phone
    list's texts, for one person."""
    view = (await home.client.get("/api/v1/home", auth=auth)).json()
    summary = (await home.client.get("/api/v1/home/summary", auth=auth)).json()
    notices = (await home.client.get(f"{EXT}/notices", auth=bearer)).json()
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
    home: HomeApi,
) -> None:
    await _seed(home)
    today = household_date()

    def day(days: int) -> str:
        return day_text(today + timedelta(days=days), today)

    bearer = await sync_token(home)
    bob = await login_as_bob(home.client)
    alice = await _four_ways(home, bearer, home.alice_id, home.auth)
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
    assert await _four_ways(home, bearer, home.bob_id, bob) == (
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
    home: HomeApi,
) -> None:
    ids = await _seed(home)
    bearer = await sync_token(home)
    home.client.cookies.clear()
    items = (await home.client.get(f"{EXT}/home/open-items", auth=bearer)).json()[
        "items"
    ]
    sink = next(i for i in items if i["title"] == "Fit the sink")
    assert (sink["state"], sink["flags"]) == ("late", ["firm_due_passed"])
    assert [b["name"] for b in sink["blocked_by"]] == ["Order tiles"]
    assert sink["waiting_on"]["name"] == "Ace Roofing"
    assert ids


async def test_the_owner_ticks_a_contractors_task_and_the_other_is_refused(
    home: HomeApi,
) -> None:
    ids = await _seed(home)
    bearer = await sync_token(home)
    ref = await home.ref(ids["Fit the sink"])
    home.client.cookies.clear()

    async def tick(person: str) -> int:
        response = await home.client.post(
            f"{EXT}/notices/items/{ref}/done",
            json={
                "person_id": person,
                "event_id": str(uuid4()),
                "at": "2026-12-10T09:00:00Z",
            },
            auth=bearer,
        )
        return response.status_code

    assert await tick(home.bob_id) == 403
    assert await tick(home.alice_id) == 200
