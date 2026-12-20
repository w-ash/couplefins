"""v1.20.4: a field edited where it is read, with the write the read names, and its
Undo."""

from collections.abc import Iterator
from datetime import timedelta
from typing import Any
from uuid import UUID

from httpx import Response
import pytest

from src.application.runner import execute_use_case
from src.application.use_cases._shared.home_writes import Actor, WriteContext
from src.application.use_cases._shared.household_clock import household_date
from src.application.use_cases.home.records import create_phase
from src.application.use_cases.home.undo import undo_counts
from tests.integration.conftest import CookieAuth, Couple
from tests.integration.home._home import WHY, HomeApi


async def _send(home: HomeApi, method: str, path: str, body: dict[str, Any]) -> str:
    response = await home.client.request(
        method, f"/api/v1/home{path}", json=body, auth=home.auth
    )
    assert response.status_code == 200, f"{path} {body}: {response.text}"
    sent = response.json()
    assert set(sent) == {"id", "change_id"}
    return sent["change_id"]


async def _pick(
    home: HomeApi,
    item: str,
    picker: dict[str, Any],
    value: object,
    asked: str | None = None,
) -> str:
    """Send the write a picker names, as the page does."""
    write = picker["write"]
    if write["route"] == "parent":
        group = {"kind": "step", "parent_id": value}
        return await _send(home, "POST", f"/items/{item}/reorder", {"group": group})
    if write["route"] == "item_date":
        body = {"value": value, "source": picker["source"] or "A call", "why": WHY}
        path = f"/items/{item}/dates/{write['date_kind']}"
        return await _send(home, "PUT", path, body)
    changes = {
        write["field"]: value,
        **write["also_clear" if value is None else "also"],
        **({picker["next"]["picker"]["write"]["field"]: asked} if asked else {}),
    }
    return await _send(
        home, "PATCH", f"/items/{item}", {"changes": changes, "why": WHY}
    )


async def _undo(home: HomeApi, change: str, auth: CookieAuth | None = None) -> Response:
    return await home.client.post(
        f"/api/v1/home/changes/{change}/undo", auth=auth or home.auth
    )


async def _set_date(
    home: HomeApi, item: str, value: str, source: str = "A call"
) -> str:
    body = {"value": value, "source": source, "why": WHY}
    return await _send(home, "PUT", f"/items/{item}/dates/finish", body)


async def _finish(home: HomeApi, item: str) -> tuple[str | None, str] | None:
    dates = (await home.items())[item]["dates"]
    return next(
        ((d["value"], d["source"]) for d in dates if d["kind"] == "finish"), None
    )


@pytest.fixture
async def roof(home: HomeApi) -> str:
    return await home.create("project", "Roof")


@pytest.fixture
async def task(home: HomeApi, roof: str) -> str:
    return await home.create("task", "Book a start date", roof)


def _pickers(record: dict[str, Any]) -> Iterator[tuple[str, dict[str, Any]]]:
    """Every picker of a record, with the key of what it edits."""
    yield "title", record["title_picker"]
    yield "notes", record["notes"]["cell"]["picker"]
    yield "status", record["status"]["picker"]
    for f in record["fields"]:
        if f["cell"]["picker"] is not None:
            yield f["key"], f["cell"]["picker"]


async def test_every_picker_of_a_record_is_accepted(
    home: HomeApi, roof: str, task: str
) -> None:
    firm = await home.party("Summit Roofing")
    ctx = WriteContext(actor=Actor.person(UUID(home.alice_id)), why=WHY)
    await execute_use_case(create_phase, ctx, "Move-in", 0, {})
    await home.create("project", "Porch")
    colour = await home.create("decision", "Colour", roof)
    await home.create("option", "White", colour)
    listed = await home.get("/pickers")
    day = household_date() + timedelta(days=9)

    def values(picker: dict[str, Any]) -> list[object]:
        """The last value the picker offers, then none where it takes none."""
        if picker["kind"] == "date":
            return [day.isoformat(), *([None] if picker["nullable"] else [])]
        if picker["kind"] == "text":
            number = picker["write"]["field"] == "lead_time_days"
            return [
                "12" if number else "Words",
                *([None] if picker["nullable"] else []),
            ]
        offered = [c["value"] for c in picker["choices"]]
        if picker["pickers_key"]:
            offered += [c["value"] for c in listed[picker["pickers_key"]]]
        assert offered
        filled = [v for v in offered if v is not None][-1]
        return [filled, *([None] if None in offered else [])]

    for path, item in (("projects", roof), ("decisions", colour), ("tasks", task)):
        keys = [key for key, _ in _pickers(await home.get(f"/{path}/{item}"))]
        # A decision's firm due needs the fallback, which is set before and cleared
        # with none.
        keys.sort(key=lambda k: (k == "status", k == "firm_due"))
        clears: list[str] = []
        for key in [*keys, "set_by", "asked_on", "expect_by"]:
            picker = dict(_pickers(await home.get(f"/{path}/{item}")))[key]
            first, *none = values(picker)
            assert first not in {None, ""}
            asked = firm if picker["next"] else None
            await _pick(home, item, picker, first, asked)
            if none:
                clears.append(key)
        for key in reversed(dict.fromkeys(clears)):
            picker = dict(_pickers(await home.get(f"/{path}/{item}"))).get(key)
            if picker is not None:
                await _pick(home, item, picker, None)


async def test_my_date_change_undoes(home: HomeApi, task: str) -> None:
    await _set_date(home, task, "2027-01-04", "Email")
    moved = await _set_date(home, task, "2027-01-09")
    assert await _finish(home, task) == ("2027-01-09", "A call")
    assert (await _undo(home, moved)).json() == {"undone": True}
    assert await _finish(home, task) == ("2027-01-04", "Email")
    states = [(c["field"], c["state"]) for c in await home.history(task)]
    assert ("finish", "undone") in states
    again = await _undo(home, moved)
    assert again.status_code == 422, again.text


async def test_a_first_date_undoes_to_none(home: HomeApi, task: str) -> None:
    change = await _set_date(home, task, "2027-01-04")
    assert (await _undo(home, change)).json() == {"undone": True}
    found = await _finish(home, task)
    assert found is not None
    assert found[0] is None


async def test_my_undo_is_refused_once_the_date_moved(home: HomeApi, task: str) -> None:
    first = await _set_date(home, task, "2027-01-04")
    await _set_date(home, task, "2027-01-09")
    assert (await _undo(home, first)).json() == {"undone": False}
    assert await _finish(home, task) == ("2027-01-09", "A call")


async def test_another_persons_date_change_is_not_mine_to_undo(
    home: HomeApi, task: str, couple: Couple
) -> None:
    change = await _set_date(home, task, "2027-01-04")
    refused = await _undo(home, change, couple.bob)
    assert refused.status_code == 422, refused.text
    assert "your own, can be undone" in refused.text
    assert await _finish(home, task) == ("2027-01-04", "A call")


async def test_i_undo_my_date_on_an_item_the_other_person_owns(
    home: HomeApi, couple: Couple
) -> None:
    porch = await home.create("project", "Porch", owner_person_id=couple.bob_id)
    change = await _set_date(home, porch, "2027-01-04")
    assert (await _undo(home, change)).json() == {"undone": True}


@pytest.mark.parametrize(("kind", "name"), [("parties", "Summit"), ("places", "Attic")])
async def test_my_party_or_place_change_undoes_and_the_others_does_not(
    home: HomeApi, couple: Couple, kind: str, name: str
) -> None:
    made = await (home.party(name) if kind == "parties" else home.place(name))
    response = await home.client.patch(
        f"/api/v1/home/{kind}/{made}",
        json={"changes": {"name": "Pine"}, "why": WHY},
        auth=home.auth,
    )
    assert response.status_code == 200, response.text
    change = next(c["id"] for c in await home.history(made) if c["new_value"] == "Pine")
    assert (await _undo(home, change, couple.bob)).status_code == 422
    assert (await _undo(home, change)).json() == {"undone": True}
    assert (await home.get(f"/{kind}/{made}"))["title"] == name


async def test_a_wait_undoes_whole(home: HomeApi, task: str) -> None:
    firm = await home.party("Summit Roofing")

    async def waits() -> dict[str, Any]:
        fields = (await home.get(f"/tasks/{task}"))["fields"]
        return next(f for f in fields if f["key"] == "waits")["cell"]

    change = await _pick(home, task, (await waits())["picker"], firm)
    item = (await home.items())[task]
    assert item["waiting_on_party_id"] == firm
    assert item["asked_on"] == household_date().isoformat()
    assert (await _undo(home, change)).json() == {"undone": True}
    item = (await home.items())[task]
    assert (item["waiting_on_party_id"], item["asked_on"]) == (None, None)


async def test_undone_counts_leave_out_people(home: HomeApi, task: str) -> None:
    await _undo(home, await _set_date(home, task, "2027-01-04"))
    assert await execute_use_case(undo_counts) == {}


async def test_the_value_seen_is_kept_beside_a_date(home: HomeApi, task: str) -> None:
    await _set_date(home, task, "2027-01-04")
    body = {
        "value": "2027-01-09",
        "source": "A call",
        "why": WHY,
        "expect": "2027-01-02",
    }
    await _send(home, "PUT", f"/items/{task}/dates/finish", body)
    moved = next(c for c in await home.history(task) if c["new_value"] == "2027-01-09")
    assert moved["value_read"] == "2027-01-02"


@pytest.mark.parametrize(
    ("field", "value", "words"),
    [
        ("lead_time_days", "soon", "Lead time is a whole number of days, 0 or more"),
        ("lead_time_days", "-1", "Lead time is a whole number of days, 0 or more"),
        ("title", "a" * 301, "A title has at most 300 characters"),
    ],
)
async def test_a_typed_value_is_refused_in_plain_words(
    home: HomeApi, task: str, field: str, value: str, words: str
) -> None:
    refused = await home.client.patch(
        f"/api/v1/home/items/{task}",
        json={"changes": {field: value}, "why": WHY},
        auth=home.auth,
    )
    assert refused.status_code == 422, refused.text
    assert refused.json()["error"]["message"] == words
