"""The live event names what a home write touched: its record kinds and ids."""

from collections.abc import Callable
from typing import Any
from uuid import uuid4

from src.application.chat.home_tools import handle_update_item
from src.interface.api.routes.chat import _handle_confirmation  # pyright: ignore[reportPrivateUsage]
from src.interface.api.schemas.chat import ChatRequest, ConfirmationInput
from tests.integration.home._home import HomeApi, chat_as_alice, sync_token
from tests.integration.home.test_money import PUSH, _push

type Heard = Callable[[], list[dict[str, Any]]]

EXT = "/api/ext/v1"


def _home(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [e for e in events if e["entity"] == "home"]


async def test_a_page_write_names_its_kind_and_record(
    home: HomeApi, heard: Heard
) -> None:
    project = await home.create("project", "Fence")

    assert _home(heard()) == [{"entity": "home", "kinds": ["item"], "ids": [project]}]


async def test_each_write_names_its_own_kind_and_record_in_its_own_event(
    home: HomeApi, heard: Heard
) -> None:
    project = await home.create("project", "Fence")
    task = await home.create("task", "Buy posts", project)
    other = await home.create("task", "Dig holes", project)
    heard()

    assert (await home.add_blocker(task, other)).status_code == 201
    await home.set_date(task, "finish", "2026-12-15")

    blocker, date = _home(heard())
    assert (blocker["kinds"], blocker["ids"]) == (["blocker"], [task])
    assert (date["kinds"], date["ids"]) == (["item_date"], [task])


async def test_a_merge_names_both_items(home: HomeApi, heard: Heard) -> None:
    project = await home.create("project", "Fence")
    one = await home.create("task", "Buy posts", project)
    two = await home.create("task", "Buy rails", project)
    heard()

    response = await home.post(f"/items/{one}/merge", {"into_id": two})

    assert response.status_code == 200, response.text
    [event] = _home(heard())
    assert event["kinds"] == ["item"]
    assert sorted(event["ids"]) == sorted([one, two])


async def test_a_notice_tick_and_capture_name_their_records(
    home: HomeApi, heard: Heard
) -> None:
    project = await home.create("project", "Fence")
    task = await home.create("task", "Buy posts", project)
    ref = await home.ref(task)
    bearer = await sync_token(home)
    heard()
    at = "2026-12-10T09:00:00+00:00"

    tick = await home.client.post(
        f"{EXT}/notices/items/{ref}/done",
        json={"person_id": home.alice_id, "event_id": str(uuid4()), "at": at},
        auth=bearer,
    )
    capture = await home.client.post(
        f"{EXT}/notices/captures",
        json={
            "person_id": home.alice_id,
            "event_id": str(uuid4()),
            "text": "Call the fencer",
            "at": at,
        },
        auth=bearer,
    )

    assert tick.status_code == 200, tick.text
    assert capture.status_code == 200, capture.text
    ticked, captured = _home(heard())
    assert (ticked["kinds"], ticked["ids"]) == (["item"], [task])
    assert (captured["kinds"], captured["ids"]) == (["capture"], [capture.json()["id"]])


async def test_a_snapshot_push_has_no_change_rows(home: HomeApi, heard: Heard) -> None:
    bearer = await sync_token(home)
    home.client.cookies.clear()
    heard()

    response = await home.client.put(PUSH, json=_push(), auth=bearer)

    assert response.status_code == 200, response.text
    assert _home(heard()) == [{"entity": "home", "kinds": [], "ids": []}]


async def test_a_refused_write_sends_nothing(home: HomeApi, heard: Heard) -> None:
    heard()

    response = await home.post(f"/items/{uuid4()}/merge", {"into_id": str(uuid4())})

    assert response.status_code == 404
    assert _home(heard()) == []


async def test_a_confirmed_chat_write_names_its_kind_and_record(
    home: HomeApi, heard: Heard
) -> None:
    project = await home.create("project", "Fence")
    ref = await home.ref(project)
    ctx = await chat_as_alice()
    proposal = await handle_update_item(
        {"item": ref, "title": "Fence and gate", "why": "Bigger job"}, ctx
    )
    heard()

    await _handle_confirmation(
        ChatRequest(
            messages=[{"role": "user", "content": "yes"}],
            confirmation=ConfirmationInput(
                action_id=str(proposal["action_id"]), approved=True
            ),
        ),
        ctx.current_user,
    )

    assert _home(heard()) == [{"entity": "home", "kinds": ["item"], "ids": [project]}]


async def _capture(home: HomeApi, text: str = "Ask about gates") -> str:
    bearer = await sync_token(home)
    response = await home.client.post(
        f"{EXT}/notices/captures",
        json={
            "person_id": home.alice_id,
            "event_id": str(uuid4()),
            "text": text,
            "at": "2026-12-10T09:00:00+00:00",
        },
        auth=bearer,
    )
    assert response.status_code == 200, response.text
    return response.json()["id"]


async def test_one_write_can_name_several_kinds_filing_a_capture(
    home: HomeApi, heard: Heard
) -> None:
    project = await home.create("project", "Fence")
    capture = await _capture(home)
    heard()

    filed = await home.post(
        f"/captures/{capture}/file",
        {"type": "task", "title": "Ask about gates", "parent_id": project},
    )

    assert filed.status_code == 201, filed.text
    [event] = _home(heard())
    assert set(event["kinds"]) == {"capture", "item"}
    assert set(event["ids"]) == {capture, filed.json()}


async def test_undoing_a_change_names_what_the_undo_touched(
    home: HomeApi, heard: Heard
) -> None:
    project = await home.create("project", "Fence")
    capture = await _capture(home)
    filed = await home.post(
        f"/captures/{capture}/file",
        {"type": "task", "title": "Ask about gates", "parent_id": project},
    )
    assert filed.status_code == 201, filed.text
    change = (await home.history(capture))[0]["id"]
    heard()

    undone = await home.client.post(
        f"/api/v1/home/changes/{change}/undo", auth=home.auth
    )

    assert undone.status_code == 200, undone.text
    assert undone.json() == {"undone": True}
    [event] = _home(heard())
    assert "capture" in event["kinds"]
    assert capture in event["ids"]


async def test_an_untick_names_the_item(home: HomeApi, heard: Heard) -> None:
    project = await home.create("project", "Fence")
    task = await home.create("task", "Buy posts", project)
    ref = await home.ref(task)
    bearer = await sync_token(home)
    body = {"person_id": home.alice_id, "at": "2026-12-10T09:00:00+00:00"}
    done = await home.client.post(
        f"{EXT}/notices/items/{ref}/done", json={**body, "event_id": "t1"}, auth=bearer
    )
    assert done.status_code == 200, done.text
    heard()

    untick = await home.client.post(
        f"{EXT}/notices/items/{ref}/undone",
        json={**body, "event_id": "t2"},
        auth=bearer,
    )

    assert untick.status_code == 200, untick.text
    [event] = _home(heard())
    assert (event["kinds"], event["ids"]) == (["item"], [task])


async def test_ending_a_blocker_names_the_blocked_item(
    home: HomeApi, heard: Heard
) -> None:
    project = await home.create("project", "Fence")
    task = await home.create("task", "Buy posts", project)
    other = await home.create("task", "Dig holes", project)
    added = await home.add_blocker(task, other)
    heard()

    ended = await home.client.post(
        f"/api/v1/home/blockers/{added.json()}/end",
        json={"blocker_id": other, "why": "Done with it"},
        auth=home.auth,
    )

    assert ended.status_code == 200, ended.text
    assert _home(heard()) == [{"entity": "home", "kinds": ["blocker"], "ids": [task]}]


async def test_a_party_update_names_the_party(home: HomeApi, heard: Heard) -> None:
    party = (
        await home.post("/parties", {"name": "Oak Fence Co", "kind": "firm"})
    ).json()["id"]
    heard()

    response = await home.client.patch(
        f"/api/v1/home/parties/{party}",
        json={"changes": {"name": "Oak Fencing"}, "why": "Renamed"},
        auth=home.auth,
    )

    assert response.status_code == 200, response.text
    assert _home(heard()) == [{"entity": "home", "kinds": ["party"], "ids": [party]}]
