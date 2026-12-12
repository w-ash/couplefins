"""v1.17.8: the daily notice, ticks, unticks, captures, and the checker's open items."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from sqlalchemy import text

from src.application.runner import execute_use_case
from tests.integration.api._tokens import (
    Bearer,
    create_token,
    create_token_at,
    days_ago,
)
from tests.integration.conftest import login_as_bob
from tests.integration.work._work import WorkApi, sync_token

EXT = "/api/ext/v1/tracker"
NOW = datetime.now(UTC).isoformat()


async def _tick(
    work: WorkApi,
    bearer: Bearer,
    ref: str,
    person: str,
    kind: str = "done",
    event: str | None = None,
):
    return await work.client.post(
        f"{EXT}/items/{ref}/{kind}",
        json={"person_id": person, "event_id": event or str(uuid4()), "at": NOW},
        auth=bearer,
    )


async def _notice(work: WorkApi, bearer: Bearer, person: str) -> dict[str, Any]:
    body = (
        await work.client.get(
            f"{EXT}/notices", params={"date": "2026-12-10"}, auth=bearer
        )
    ).json()
    return next(n for n in body["notices"] if n["person_id"] == person)


async def test_one_notice_per_person_with_firm_dues_first(work: WorkApi) -> None:
    project = await work.create("project", "Fence")
    firm = (
        await work.post("/parties", {"name": "A city office", "kind": "agency"})
    ).json()["id"]
    await work.create(
        "task", "File the permit", project,
        firm_due="2027-01-15", firm_due_set_by_party_id=firm, miss_cost="a fine",
    )  # fmt: skip
    await work.create("task", "Buy posts", project)
    bearer = await sync_token(work)
    body = (
        await work.client.get(
            f"{EXT}/notices", params={"date": "2026-12-10"}, auth=bearer
        )
    ).json()
    assert body["date"] == "2026-12-10"
    assert sorted(n["name"] for n in body["notices"]) == ["Alice", "Bob"]
    alice = await _notice(work, bearer, work.alice_id)
    assert alice["sections"][0]["heading"] == "Firm dues"
    assert alice["sections"][0]["lines"] == [
        "File the permit · 2027-01-15 · A city office · a fine"
    ]
    first_view = await work.get("")
    assert [line["title"] for line in first_view["firm_dues"]] == ["File the permit"]


async def test_notice_keeps_five_lines_and_counts_the_rest(work: WorkApi) -> None:
    project = await work.create("project", "Fence")
    for n in range(7):
        await work.create("task", f"Job {n}", project)
    bearer = await sync_token(work)
    alice = await _notice(work, bearer, work.alice_id)
    mine = next(s for s in alice["sections"] if s["heading"].startswith("Yours"))
    assert len(mine["lines"]) == 6
    assert mine["lines"][-1] == "and 2 more"
    assert len((await work.get(""))["needs_you"]) == 7


async def test_notice_and_page_word_a_flag_alike(work: WorkApi) -> None:
    project = await work.create("project", "Fence")
    firm = (
        await work.post("/parties", {"name": "Oak Fence Co", "kind": "firm"})
    ).json()["id"]
    await work.create(
        "task", "Fence quote", project, waiting_on_party_id=firm, asked_on="2026-11-02"
    )
    bearer = await sync_token(work)
    alice = await _notice(work, bearer, work.alice_id)
    [waiting] = next(
        s["lines"] for s in alice["sections"] if s["heading"] == "Waiting on others"
    )
    [line] = (await work.get(""))["waiting"]
    assert waiting == f"Fence quote · Oak Fence Co · {line['flag']}"
    assert line["flag"].startswith("Asked Nov 2, no answer in two weeks.")


async def test_notice_names_a_token_near_expiry(work: WorkApi) -> None:
    await create_token_at(days_ago(80), name="old-sync", role="sync")
    bearer = await sync_token(work)
    alice = await _notice(work, bearer, work.alice_id)
    tokens = next(s for s in alice["sections"] if s["heading"] == "Tokens expiring")
    assert tokens["lines"] == ["old-sync: rotate it on the Settings page"]


async def test_tick_then_untick_as_the_person(work: WorkApi) -> None:
    project = await work.create("project", "Fence")
    task = await work.create("task", "Buy posts", project)
    ref = await work.ref(task)
    bearer = await sync_token(work)
    work.client.cookies.clear()
    tick = await _tick(work, bearer, ref, work.alice_id)
    assert tick.json() == {"ref": ref, "status": "done", "state": "applied"}
    history = await work.history(task)
    done = next(
        c for c in history if c["field"] == "status" and c["new_value"] == "done"
    )
    assert (done["person_id"], done["channel"]) == (work.alice_id, "notice")
    untick = await _tick(work, bearer, ref, work.alice_id, "undone")
    assert untick.json() == {"ref": ref, "status": "open", "state": "applied"}


async def test_untick_after_a_change_is_held(work: WorkApi) -> None:
    project = await work.create("project", "Fence")
    task = await work.create("task", "Buy posts", project)
    ref = await work.ref(task)
    bearer = await sync_token(work)
    await _tick(work, bearer, ref, work.alice_id)
    await work.client.patch(
        f"/api/v1/work/items/{task}",
        json={"changes": {"title": "Buy oak posts"}, "why": "clearer"},
        auth=work.auth,
    )
    untick = await _tick(work, bearer, ref, work.alice_id, "undone")
    assert untick.json()["state"] == "held"
    held = await work.get("/held")
    assert [(h["field"], h["old_value"], h["new_value"]) for h in held] == [
        ("status", "done", "open")
    ]


async def test_tick_by_someone_who_neither_owns_nor_does_is_refused(
    work: WorkApi,
) -> None:
    project = await work.create("project", "Fence")
    task = await work.create("task", "Buy posts", project)
    bearer = await sync_token(work)
    refused = await _tick(work, bearer, await work.ref(task), work.bob_id)
    assert refused.status_code == 403
    bob_party = (
        await work.post(
            "/parties",
            {"name": "Bob", "kind": "person", "fields": {"person_id": work.bob_id}},
        )
    ).json()["id"]
    await work.client.patch(
        f"/api/v1/work/items/{task}",
        json={"changes": {"doer_party_id": bob_party}, "why": "Bob does it"},
        auth=work.auth,
    )
    assert (
        await _tick(work, bearer, await work.ref(task), work.bob_id)
    ).status_code == 200


async def test_an_event_sent_twice_lands_once(work: WorkApi) -> None:
    project = await work.create("project", "Fence")
    task = await work.create("task", "Buy posts", project)
    ref = await work.ref(task)
    bearer = await sync_token(work)
    first = await _tick(work, bearer, ref, work.alice_id, event="frigg:r1:done:t")
    again = await _tick(work, bearer, ref, work.alice_id, event="frigg:r1:done:t")
    assert first.json() == again.json()
    ticks = [c for c in await work.history(task) if c["channel"] == "notice"]
    assert len(ticks) == 1
    body = {
        "person_id": work.alice_id,
        "event_id": "frigg:r2:capture:t",
        "text": "Call the fencer",
        "at": NOW,
    }
    one = await work.client.post(f"{EXT}/captures", json=body, auth=bearer)
    two = await work.client.post(f"{EXT}/captures", json=body, auth=bearer)
    assert one.json() == two.json()
    assert len((await work.get(""))["captures"]) == 1


async def test_capture_shows_on_first_view_then_files_into_an_item(
    work: WorkApi,
) -> None:
    project = await work.create("project", "Fence")
    bearer = await sync_token(work)
    capture = await work.client.post(
        f"{EXT}/captures",
        json={
            "person_id": work.alice_id,
            "event_id": "e1",
            "text": "Ask about gates",
            "at": NOW,
        },
        auth=bearer,
    )
    capture_id = capture.json()["id"]
    view = await work.get("")
    assert [c["text"] for c in view["captures"]] == ["Ask about gates"]
    bob = await login_as_bob(work.client)
    assert (await work.client.get("/api/v1/work", auth=bob)).json()["captures"] == []
    export = (await work.client.get(f"{EXT}/export", auth=bearer)).json()
    assert export["captures"][0]["text"] == "Ask about gates"
    assert export["captures"][0]["filed_as"] is None
    filed = await work.post(
        f"/captures/{capture_id}/file",
        {"type": "task", "title": "Ask about gates", "parent_id": project},
    )
    assert filed.status_code == 201, filed.text
    assert (await work.get(""))["captures"] == []
    export = (await work.client.get(f"{EXT}/export", auth=bearer)).json()
    assert export["captures"][0]["filed_as"] == await work.ref(filed.json())


async def test_open_items_for_the_checker(work: WorkApi) -> None:
    project = await work.create("project", "Fence")
    open_task = await work.create("task", "Buy posts", project)
    await work.create("task", "Old job", project, status="done")
    await work.set_date(
        open_task,
        "started",
        (datetime.now(UTC) - timedelta(days=30)).date().isoformat(),
    )

    async def age(uow: Any) -> None:
        async with uow:
            await uow._session.execute(
                text("UPDATE tracker_changes SET at = :at WHERE record_id = :id"),
                {
                    "at": (datetime.now(UTC) - timedelta(days=20)).isoformat(),
                    "id": open_task,
                },
            )
            await uow.commit()

    await execute_use_case(age)
    _, checker = await create_token(
        work.client,
        work.auth,
        name="checker",
        role="agent-write",
        for_person_id=work.alice_id,
    )
    work.client.cookies.clear()
    body = (await work.client.get(f"{EXT}/open-items", auth=checker)).json()
    titles = {i["title"]: i for i in body["items"]}
    assert set(titles) == {"Fence", "Buy posts"}
    assert "no_news" in titles["Buy posts"]["flags"]
    for key in ("doer", "waiting_on", "asked_on", "booked", "firm_due"):
        assert key in titles["Buy posts"]


async def _alice_capture(work: WorkApi, text: str) -> str:
    response = await work.client.post(
        f"{EXT}/captures",
        json={
            "person_id": work.alice_id,
            "event_id": str(uuid4()),
            "text": text,
            "at": NOW,
        },
        auth=await sync_token(work),
    )
    return response.json()["id"]


async def test_a_person_files_a_capture_onto_an_existing_item(work: WorkApi) -> None:
    project = await work.create("project", "Fence")
    task = await work.create("task", "Buy posts", project)
    capture_id = await _alice_capture(work, "Posts come in two heights")
    both = await work.post(
        f"/captures/{capture_id}/file", {"item_id": task, "title": "Posts"}
    )
    assert both.status_code == 422
    bob = await login_as_bob(work.client)
    refused = await work.client.post(
        f"/api/v1/work/captures/{capture_id}/file",
        json={"item_id": task, "why": "mine now"},
        auth=bob,
    )
    assert refused.status_code == 403
    filed = await work.post(f"/captures/{capture_id}/file", {"item_id": task})
    assert filed.status_code == 201, filed.text
    assert filed.json() == task
    assert (await work.get(""))["captures"] == []
    [change] = [c for c in await work.history(task) if c["field"] == "capture"]
    assert (change["person_id"], change["new_value"]) == (
        work.alice_id,
        "Posts come in two heights",
    )
    assert change["source"].startswith("Captured on the daily notice")
    assert (await work.items())[task]["status"] == "open"
