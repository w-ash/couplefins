"""v1.17.8: the daily notice, ticks, unticks, captures, and the checker's open items."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text

from src.application.runner import execute_use_case
from src.application.use_cases._shared.home_writes import Actor, WriteContext
from src.application.use_cases.home.agent_writes import (
    AgentCreateCommand,
    agent_create_item,
)
from src.application.use_cases.service_tokens import ServicePrincipal
from tests.conftest import EVENING, EXAMPLE_ZONE
from tests.integration.api._tokens import (
    Bearer,
    create_token,
    create_token_at,
    days_ago,
)
from tests.integration.conftest import login_as_bob
from tests.integration.home._home import HomeApi, first_view_of, sync_token

EXT = "/api/ext/v1"
NOW = datetime.now(UTC).isoformat()
OLD = datetime(2026, 11, 1, 12, tzinfo=UTC)
NEWS_DAY = datetime(2026, 12, 9, 12, tzinfo=UTC)


async def _restamp(at: datetime) -> None:
    """Move every change that landed after Dec 1 to ``at``."""

    async def run(uow: Any) -> None:
        async with uow:
            await uow._session.execute(
                text("UPDATE changes SET at = :at WHERE at > :after"),
                {"at": at.isoformat(), "after": "2026-12-01"},
            )
            await uow.commit()

    await execute_use_case(run)


async def _party(home: HomeApi, name: str, kind: str, **fields: str) -> str:
    response = await home.post(
        "/parties", {"name": name, "kind": kind, "fields": fields}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _seed(home: HomeApi) -> tuple[dict[str, str], Bearer]:
    """A fence project for Alice: a late task, a wait past its ask, a shared task, two
    decisions (one blocked), and a capture, all from Nov 1. On Dec 9 Alice adds a
    shared task, Bob marks the other shared task done, and an agent proposes a task.
    Return some items' ids by title, and the sync job's token."""
    both = await _party(home, "Alice and Bob", "group")
    await _party(home, "Alice", "person", person_id=home.alice_id, member_of_id=both)
    await _party(home, "Bob", "person", person_id=home.bob_id, member_of_id=both)
    oak = await _party(home, "Oak Fence Co", "firm")
    fence = await home.create("project", "Fence")
    buy = await home.create("task", "Buy posts", fence)
    await home.set_date(buy, "finish", "2026-12-01")
    quote = await home.create(
        "task", "Fence quote", fence, waiting_on_party_id=oak, asked_on="2026-11-02"
    )
    brush = await home.create("task", "Clear the brush", fence, doer_party_id=both)
    await home.create("decision", "Choose the gate latch", fence)
    stain = await home.create("decision", "Pick the stain", fence)
    assert (await home.add_blocker(stain, buy)).status_code == 201
    bearer = await sync_token(home)
    capture = await home.client.post(
        f"{EXT}/notices/captures",
        json={
            "person_id": home.alice_id,
            "event_id": "seed-capture",
            "text": "Ask about gates",
            "at": OLD.isoformat(),
        },
        auth=bearer,
    )
    assert capture.status_code == 200, capture.text
    await _restamp(OLD)

    gate = await home.create("task", "Paint the gate", fence, doer_party_id=both)
    await home.set_date(gate, "finish", "2026-12-15")
    bob = await login_as_bob(home.client)
    done = await home.client.patch(
        f"/api/v1/home/items/{brush}",
        json={"changes": {"status": "done"}, "why": "Cleared it"},
        auth=bob,
    )
    assert done.status_code == 200, done.text
    checker = ServicePrincipal(
        name="checker",
        role="agent-write",
        for_person_id=UUID(home.alice_id),
        expires_at=NEWS_DAY,
        expiring_soon=False,
    )
    await execute_use_case(
        agent_create_item,
        AgentCreateCommand(
            type="task",
            title="Add a gate spring",
            parent_id=UUID(fence),
            ctx=WriteContext(
                actor=Actor.agent(checker, None),
                why="The latch quote names a spring",
                source="email from Oak Fence Co",
            ),
        ),
    )
    await _restamp(NEWS_DAY)
    return {"Buy posts": buy, "Fence quote": quote, "Paint the gate": gate}, bearer


async def _tick(
    home: HomeApi,
    bearer: Bearer,
    ref: str,
    person: str,
    kind: str = "done",
    event: str | None = None,
):
    return await home.client.post(
        f"{EXT}/notices/items/{ref}/{kind}",
        json={"person_id": person, "event_id": event or str(uuid4()), "at": NOW},
        auth=bearer,
    )


async def _notice(
    home: HomeApi, bearer: Bearer, person: str, day: str = "2026-12-10"
) -> dict[str, Any]:
    body = (
        await home.client.get(f"{EXT}/notices", params={"date": day}, auth=bearer)
    ).json()
    return next(n for n in body["notices"] if n["person_id"] == person)


async def test_the_notice_says_what_changed_and_what_needs_each_person(
    home: HomeApi,
) -> None:
    ids, bearer = await _seed(home)
    refs = {title: await home.ref(i) for title, i in ids.items()}
    body = (
        await home.client.get(
            f"{EXT}/notices", params={"date": "2026-12-10"}, auth=bearer
        )
    ).json()
    assert body == {
        "date": "2026-12-10",
        "notices": [
            {
                "person_id": home.alice_id,
                "name": "Alice",
                "sections": [
                    {
                        "heading": "New since Dec 9",
                        "lines": [
                            "Clear the brush · Marked done by Bob",
                            "Add a gate spring · Added by checker",
                        ],
                    },
                    {
                        "heading": "Needs you",
                        "lines": [
                            "Buy posts · Fence · Due Dec 1 · Late",
                            "Fence quote · Fence · Waits on Oak Fence Co, asked Nov 2."
                            " No answer yet: ask again?",
                            "Paint the gate · Fence · Due Dec 15",
                        ],
                    },
                    {
                        "heading": "On the Home page",
                        "lines": [
                            "1 to decide: Choose the gate latch",
                            "1 capture to file",
                            "1 agent change on your items",
                        ],
                    },
                ],
                "reminders": [
                    {"ref": refs["Buy posts"], "text": "Buy posts"},
                    {"ref": refs["Fence quote"], "text": "Fence quote"},
                    {"ref": refs["Paint the gate"], "text": "Paint the gate"},
                ],
            },
            {
                "person_id": home.bob_id,
                "name": "Bob",
                "sections": [
                    {
                        "heading": "New since Dec 9",
                        "lines": ["Paint the gate · Added by Alice"],
                    },
                    {
                        "heading": "Needs you",
                        "lines": ["Paint the gate · Fence · Due Dec 15"],
                    },
                    {
                        "heading": "On the Home page",
                        "lines": ["1 to decide: Choose the gate latch"],
                    },
                ],
                "reminders": [
                    {"ref": refs["Paint the gate"], "text": "Paint the gate"},
                ],
            },
        ],
    }
    page = await first_view_of(home.alice_id)
    # The page is as of now, not the notice's day, so which dates have passed, and with
    # them the order, moves with the calendar.
    assert {line.item.title for line in page.needs_you} == {
        "Buy posts",
        "Fence quote",
        "Paint the gate",
    }


async def test_a_quiet_day_says_nothing_new(home: HomeApi) -> None:
    _, bearer = await _seed(home)
    alice = await _notice(home, bearer, home.alice_id, "2026-12-11")
    assert [s["heading"] for s in alice["sections"]] == [
        "Needs you",
        "On the Home page",
    ]


async def test_a_shared_task_ticked_from_one_phone_list_leaves_both(
    home: HomeApi,
) -> None:
    ids, bearer = await _seed(home)
    gate = await home.ref(ids["Paint the gate"])
    home.client.cookies.clear()
    tick = await _tick(home, bearer, gate, home.bob_id)
    assert tick.json() == {"ref": gate, "status": "done"}
    for person in (home.alice_id, home.bob_id):
        notice = await _notice(home, bearer, person, "2026-12-10")
        assert gate not in [r["ref"] for r in notice["reminders"]]
    untick = await _tick(home, bearer, gate, home.bob_id, "undone")
    assert untick.json() == {"ref": gate, "status": "open"}
    bob = await _notice(home, bearer, home.bob_id, "2026-12-10")
    assert gate in [r["ref"] for r in bob["reminders"]]


async def test_notice_names_a_token_near_expiry(home: HomeApi) -> None:
    await create_token_at(days_ago(80), name="old-sync", role="sync")
    bearer = await sync_token(home)
    # As of today: the warning window runs from the token's real creation time.
    today = datetime.now(UTC).date().isoformat()
    alice = await _notice(home, bearer, home.alice_id, today)
    tokens = next(s for s in alice["sections"] if s["heading"] == "Tokens expiring")
    assert tokens["lines"] == ["old-sync: rotate it on the Settings page"]


async def test_tick_then_untick_as_the_person(home: HomeApi) -> None:
    project = await home.create("project", "Fence")
    task = await home.create("task", "Buy posts", project)
    ref = await home.ref(task)
    bearer = await sync_token(home)
    home.client.cookies.clear()
    tick = await _tick(home, bearer, ref, home.alice_id)
    assert tick.json() == {"ref": ref, "status": "done"}
    history = await home.history(task)
    done = next(
        c for c in history if c["field"] == "status" and c["new_value"] == "done"
    )
    assert (done["person_id"], done["channel"]) == (home.alice_id, "notice")
    untick = await _tick(home, bearer, ref, home.alice_id, "undone")
    assert untick.json() == {"ref": ref, "status": "open"}


async def test_untick_after_a_change_reopens_a_done_item(home: HomeApi) -> None:
    project = await home.create("project", "Fence")
    task = await home.create("task", "Buy posts", project)
    ref = await home.ref(task)
    bearer = await sync_token(home)
    await home.client.patch(
        f"/api/v1/home/items/{task}",
        json={"changes": {"status": "on_hold"}, "why": "waiting on wood"},
        auth=home.auth,
    )
    await _tick(home, bearer, ref, home.alice_id)
    await home.client.patch(
        f"/api/v1/home/items/{task}",
        json={"changes": {"title": "Buy oak posts"}, "why": "clearer"},
        auth=home.auth,
    )
    untick = await _tick(home, bearer, ref, home.alice_id, "undone")
    assert untick.json() == {"ref": ref, "status": "on_hold"}
    reopened = next(
        c
        for c in await home.history(task)
        if c["field"] == "status" and c["new_value"] == "on_hold"
    )
    assert reopened["reverses_change_id"] is not None


async def test_untick_of_an_item_not_done_changes_nothing(home: HomeApi) -> None:
    project = await home.create("project", "Fence")
    task = await home.create("task", "Buy posts", project)
    ref = await home.ref(task)
    bearer = await sync_token(home)
    await _tick(home, bearer, ref, home.alice_id)
    await home.client.patch(
        f"/api/v1/home/items/{task}",
        json={"changes": {"status": "open"}, "why": "not finished"},
        auth=home.auth,
    )
    before = await home.history(task)
    untick = await _tick(home, bearer, ref, home.alice_id, "undone")
    assert untick.json() == {"ref": ref, "status": "open"}
    assert await home.history(task) == before


async def test_tick_by_someone_who_neither_owns_nor_does_is_refused(
    home: HomeApi,
) -> None:
    project = await home.create("project", "Fence")
    task = await home.create("task", "Buy posts", project)
    bearer = await sync_token(home)
    refused = await _tick(home, bearer, await home.ref(task), home.bob_id)
    assert refused.status_code == 403
    bob_party = (
        await home.post(
            "/parties",
            {"name": "Bob", "kind": "person", "fields": {"person_id": home.bob_id}},
        )
    ).json()["id"]
    await home.client.patch(
        f"/api/v1/home/items/{task}",
        json={"changes": {"doer_party_id": bob_party}, "why": "Bob does it"},
        auth=home.auth,
    )
    assert (
        await _tick(home, bearer, await home.ref(task), home.bob_id)
    ).status_code == 200


async def test_an_event_sent_twice_lands_once(home: HomeApi) -> None:
    project = await home.create("project", "Fence")
    task = await home.create("task", "Buy posts", project)
    ref = await home.ref(task)
    bearer = await sync_token(home)
    first = await _tick(home, bearer, ref, home.alice_id, event="frigg:r1:done:t")
    again = await _tick(home, bearer, ref, home.alice_id, event="frigg:r1:done:t")
    assert first.json() == again.json()
    ticks = [c for c in await home.history(task) if c["channel"] == "notice"]
    assert len(ticks) == 1
    body = {
        "person_id": home.alice_id,
        "event_id": "frigg:r2:capture:t",
        "text": "Call the fencer",
        "at": NOW,
    }
    one = await home.client.post(f"{EXT}/notices/captures", json=body, auth=bearer)
    two = await home.client.post(f"{EXT}/notices/captures", json=body, auth=bearer)
    assert one.json() == two.json()
    assert len((await first_view_of(home.alice_id)).captures) == 1


async def test_an_event_id_names_one_kind_of_event(home: HomeApi) -> None:
    """A tick that reuses a capture's event id, or an untick a tick's, is refused."""
    project = await home.create("project", "Fence")
    task = await home.create("task", "Buy posts", project)
    ref = await home.ref(task)
    bearer = await sync_token(home)
    captured = await home.client.post(
        f"{EXT}/notices/captures",
        json={"person_id": home.alice_id, "event_id": "e1", "text": "x", "at": NOW},
        auth=bearer,
    )
    assert captured.status_code == 200, captured.text
    reused = await _tick(home, bearer, ref, home.alice_id, event="e1")
    assert reused.status_code == 422, reused.text
    assert (
        await _tick(home, bearer, ref, home.alice_id, event="e2")
    ).status_code == 200
    untick = await _tick(home, bearer, ref, home.alice_id, kind="undone", event="e2")
    assert untick.status_code == 422, untick.text


async def test_capture_shows_on_first_view_then_files_into_an_item(
    home: HomeApi,
) -> None:
    project = await home.create("project", "Fence")
    bearer = await sync_token(home)
    capture = await home.client.post(
        f"{EXT}/notices/captures",
        json={
            "person_id": home.alice_id,
            "event_id": "e1",
            "text": "Ask about gates",
            "at": NOW,
        },
        auth=bearer,
    )
    capture_id = capture.json()["id"]
    view = await first_view_of(home.alice_id)
    assert [c.text for c in view.captures] == ["Ask about gates"]
    assert (await first_view_of(home.bob_id)).captures == ()
    export = (await home.client.get(f"{EXT}/home/export", auth=bearer)).json()
    assert export["captures"][0]["text"] == "Ask about gates"
    assert export["captures"][0]["filed_as"] is None
    filed = await home.post(
        f"/captures/{capture_id}/file",
        {"type": "task", "title": "Ask about gates", "parent_id": project},
    )
    assert filed.status_code == 201, filed.text
    assert (await first_view_of(home.alice_id)).captures == ()
    export = (await home.client.get(f"{EXT}/home/export", auth=bearer)).json()
    assert export["captures"][0]["filed_as"] == await home.ref(filed.json())


async def test_open_items_for_the_checker(home: HomeApi) -> None:
    project = await home.create("project", "Fence")
    open_task = await home.create("task", "Buy posts", project)
    old_job = await home.create("task", "Old job", project)
    await home.client.patch(
        f"/api/v1/home/items/{old_job}",
        json={"changes": {"status": "done"}, "why": "Finished"},
        auth=home.auth,
    )
    await home.set_date(
        open_task,
        "started",
        (datetime.now(UTC) - timedelta(days=30)).date().isoformat(),
    )

    async def age(uow: Any) -> None:
        async with uow:
            await uow._session.execute(
                text("UPDATE changes SET at = :at WHERE record_id = :id"),
                {
                    "at": (datetime.now(UTC) - timedelta(days=20)).isoformat(),
                    "id": open_task,
                },
            )
            await uow.commit()

    await execute_use_case(age)
    _, checker = await create_token(
        home.client,
        home.auth,
        name="checker",
        role="agent-write",
        for_person_id=home.alice_id,
    )
    home.client.cookies.clear()
    body = (await home.client.get(f"{EXT}/home/open-items", auth=checker)).json()
    titles = {i["title"]: i for i in body["items"]}
    assert set(titles) == {"Fence", "Buy posts"}
    assert "no_news" in titles["Buy posts"]["flags"]
    for key in ("doer", "waiting_on", "asked_on", "booked", "firm_due"):
        assert key in titles["Buy posts"]


async def _alice_captures(home: HomeApi, *texts: str) -> list[str]:
    """Alice's captures, sent by the sync job with one token: their ids."""
    bearer = await sync_token(home)
    ids = []
    for text_ in texts:
        response = await home.client.post(
            f"{EXT}/notices/captures",
            json={
                "person_id": home.alice_id,
                "event_id": str(uuid4()),
                "text": text_,
                "at": NOW,
            },
            auth=bearer,
        )
        ids.append(response.json()["id"])
    return ids


async def test_a_person_files_a_capture_onto_an_existing_item(home: HomeApi) -> None:
    project = await home.create("project", "Fence")
    task = await home.create("task", "Buy posts", project)
    [capture_id] = await _alice_captures(home, "Posts come in two heights")
    both = await home.post(
        f"/captures/{capture_id}/file", {"item_id": task, "title": "Posts"}
    )
    assert both.status_code == 422
    filed = await home.post(f"/captures/{capture_id}/file", {"item_id": task})
    assert filed.status_code == 201, filed.text
    assert filed.json() == task
    assert (await first_view_of(home.alice_id)).captures == ()
    [change] = [c for c in await home.history(task) if c["field"] == "capture"]
    assert (change["person_id"], change["new_value"]) == (
        home.alice_id,
        "Posts come in two heights",
    )
    assert change["source"].startswith("Captured on the daily notice")
    assert (await home.items())[task]["status"] == "open"


async def test_either_person_undoes_the_others_filing_or_dismissal(
    home: HomeApi,
) -> None:
    """Bob files one of Alice's captures as a new task and dismisses the other; Alice
    undoes the filing, which drops the task, and Bob undoes his dismissal."""
    project = await home.create("project", "Fence")
    ids = await _alice_captures(home, "Paint the gate", "Ask about the gate")
    bob = await login_as_bob(home.client)
    for path, body in (
        (f"/captures/{ids[0]}/file", {"title": "Paint the gate", "parent_id": project}),
        (f"/captures/{ids[1]}/dismiss", {"reason": "Not needed"}),
    ):
        response = await home.client.post(
            f"/api/v1/home{path}", json={"why": "Sorting", **body}, auth=bob
        )
        assert response.status_code in {200, 201}, response.text
    handled = {
        row["id"]: action["target_id"]
        for view in ("filed", "dismissed")
        for row in (await home.get(f"/captures?view={view}"))["rows"]
        for action in row["cells"]["actions"]["actions"]
    }
    undo = await home.post(f"/changes/{handled[ids[0]]}/undo", {})
    assert undo.json() == {"undone": True}
    undo = await home.client.post(
        f"/api/v1/home/changes/{handled[ids[1]]}/undo", json={"why": "w"}, auth=bob
    )
    assert undo.json() == {"undone": True}
    again = await home.post(f"/changes/{handled[ids[1]]}/undo", {})
    assert again.status_code == 422, again.text
    assert {str(c.id) for c in (await first_view_of(home.alice_id)).captures} == set(
        ids
    )
    titles = {i["title"]: i["status"] for i in (await home.items()).values()}
    assert titles["Paint the gate"] == "dropped"


async def test_an_evening_change_is_on_the_next_mornings_notice(
    home: HomeApi, household_zone: Callable[[str], None]
) -> None:
    """In the household's zone, 20:00 on Aug 31 is Sep 1 in UTC: Bob's change then is
    news on the Sep 1 notice, as of Aug 31."""
    household_zone(EXAMPLE_ZONE)
    fence = await home.create("project", "Fence")
    posts = await home.create("task", "Buy posts", fence)
    bob = await login_as_bob(home.client)
    done = await home.client.patch(
        f"/api/v1/home/items/{posts}",
        json={"changes": {"status": "done"}, "why": "Bought them"},
        auth=bob,
    )
    assert done.status_code == 200, done.text
    await _restamp(EVENING)
    bearer = await sync_token(home)
    home.client.cookies.clear()
    body = (await home.client.get(f"{EXT}/notices?date=2026-09-01", auth=bearer)).json()
    alice = next(n for n in body["notices"] if n["name"] == "Alice")
    assert alice["sections"][0] == {
        "heading": "New since Aug 31",
        "lines": ["Buy posts · Marked done by Bob"],
    }


async def test_work_due_today_is_not_late_in_the_evening(
    home: HomeApi,
    household_evening: datetime,
) -> None:
    fence = await home.create("project", "Fence")
    posts = await home.create("task", "Buy posts", fence)
    await home.set_date(posts, "finish", "2026-08-31")
    assert (await home.items())[posts]["state"] != "late"
    needs_you = (await first_view_of(home.alice_id)).needs_you
    assert [(line.item.title, line.late) for line in needs_you] == [
        ("Buy posts", False)
    ]


async def test_a_big_agent_run_is_one_line_on_the_notice(home: HomeApi) -> None:
    """v1.19.2: an agent's twelve writes in one run fold into one line, by the run's
    reason; the checker's one write and Bob's change keep their own lines."""
    _, bearer = await _seed(home)
    shed = await home.create("project", "Shed")
    planner = ServicePrincipal(
        name="planner",
        role="agent-write",
        for_person_id=UUID(home.alice_id),
        expires_at=NEWS_DAY + timedelta(days=30),
        expiring_soon=False,
    )
    ctx = WriteContext(
        actor=Actor.agent(planner, None),
        why="Lay out the shed work",
        source="the shed plan",
    )
    for n in range(12):
        await execute_use_case(
            agent_create_item,
            AgentCreateCommand(
                type="task", title=f"Shed step {n}", parent_id=UUID(shed), ctx=ctx
            ),
        )
    await _restamp(NEWS_DAY)
    alice = await _notice(home, bearer, home.alice_id)
    assert alice["sections"][0] == {
        "heading": "New since Dec 9",
        "lines": [
            "Lay out the shed work · 12 changes by planner",
            "Clear the brush · Marked done by Bob",
            "Add a gate spring · Added by checker",
        ],
    }
    assert alice["sections"][2]["lines"][-1] == (
        "Agent changes on your items: Lay out the shed work · 12 changes by planner;"
        " and 1 more"
    )
    view = await first_view_of(home.alice_id)
    assert view.agent_changes == 13
    assert view.agent_line == alice["sections"][2]["lines"][-1]
