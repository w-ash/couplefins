"""v1.20.4: a field edited where it is read, with the write the read names, and its
Undo."""

import asyncio
from collections.abc import Iterator
from datetime import date, timedelta
from typing import Any
from uuid import UUID

from httpx import Response
import pytest

from src.application.runner import execute_use_case
from src.application.use_cases._shared.home_writes import Actor, WriteContext
from src.application.use_cases._shared.household_clock import household_date
from src.application.use_cases.home.item_dates import SetDateCommand, set_date
from src.application.use_cases.home.records import create_phase
from src.application.use_cases.home.undo import undo_counts
from src.domain.entities.home import Change, DateKind, ItemDate
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from tests.integration.conftest import CookieAuth, Couple
from tests.integration.home._home import WHY, HomeApi, read_all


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
    if picker["separator"] and isinstance(value, str):
        value = [name.strip() for name in value.split(picker["separator"])]
    changes = {
        write["field"]: value,
        **write["also_clear" if value is None else "also"],
        **({picker["next"]["picker"]["write"]["field"]: asked} if asked else {}),
    }
    kind = {"item": "items", "party": "parties", "place": "places"}[write["route"]]
    return await _send(
        home, "PATCH", f"/{kind}/{item}", {"changes": changes, "why": WHY}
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
    if record["notes"]:
        yield "notes", record["notes"]["cell"]["picker"]
    if record["status"]:
        yield "status", record["status"]["picker"]
    for f in record["fields"]:
        if f["cell"]["picker"] is not None:
            yield f["key"], f["cell"]["picker"]


def _values(picker: dict[str, Any], listed: dict[str, Any]) -> list[object]:
    """The last value the picker offers, then none where it takes none."""
    if picker["kind"] == "date":
        day = household_date() + timedelta(days=9)
        return [day.isoformat(), *([None] if picker["nullable"] else [])]
    if picker["kind"] == "text":
        number = picker["write"]["field"] == "lead_time_days"
        return ["12" if number else "Words", *([None] if picker["nullable"] else [])]
    offered = [c["value"] for c in picker["choices"]]
    if picker["pickers_key"]:
        offered += [
            c["value"]
            for c in listed[picker["pickers_key"]]
            if c["value"] not in picker["omits"]
        ]
    filled = [v for v in offered if v is not None][-1]
    return [filled, *([None] if None in offered else [])]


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

    for path, item in (("projects", roof), ("decisions", colour), ("tasks", task)):
        keys = [key for key, _ in _pickers(await home.get(f"/{path}/{item}"))]
        # A decision's firm due needs the fallback, which is set before and cleared
        # with none.
        keys.sort(key=lambda k: (k == "status", k == "firm_due"))
        clears: list[str] = []
        for key in [*keys, "set_by", "asked_on", "expect_by"]:
            picker = dict(_pickers(await home.get(f"/{path}/{item}")))[key]
            first, *none = _values(picker, listed)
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


async def test_two_moves_at_once_keep_both_dates(
    home: HomeApi, task: str, couple: Couple
) -> None:
    await _set_date(home, task, "2027-01-04")

    def moved(person: str, day: int) -> SetDateCommand:
        ctx = WriteContext(actor=Actor.person(UUID(person)), why=WHY)
        return SetDateCommand(
            UUID(task), "finish", date(2027, 1, day), "A call", ctx=ctx
        )

    async def alice(uow: UnitOfWorkProtocol) -> asyncio.Task[Change | None]:
        """Alice's move, held once it has read the date, for Bob's to run beside it."""
        get_for, bob = uow.item_dates.get_for, None

        async def held(item_id: UUID, kind: DateKind) -> ItemDate | None:
            nonlocal bob
            read = await get_for(item_id, kind)
            bob = asyncio.create_task(
                execute_use_case(set_date, moved(couple.bob_id, 11))
            )
            # Bob's waits for Alice's, so it ends in this time only if it read beside it.
            await asyncio.wait({bob}, timeout=1)
            return read

        uow.item_dates.get_for = held
        await set_date(uow, moved(couple.alice_id, 9))
        assert bob is not None
        return bob

    change = await (await execute_use_case(alice))
    assert change is not None
    assert [
        (c["old_value"], c["new_value"])
        for c in await home.history(task)
        if c["field"] == "finish"
    ] == [
        ("2027-01-09", "2027-01-11"),
        ("2027-01-04", "2027-01-09"),
        (None, "2027-01-04"),
    ]
    assert (await _undo(home, str(change.id), couple.bob)).json() == {"undone": True}
    assert await _finish(home, task) == ("2027-01-09", "A call")


LEAD_TIME = "Lead time is a whole number of days, 0 to 3650"


@pytest.mark.parametrize(
    ("field", "value", "words"),
    [
        ("lead_time_days", "soon", LEAD_TIME),
        ("lead_time_days", "-1", LEAD_TIME),
        ("lead_time_days", "3651", LEAD_TIME),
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


async def test_a_long_name_or_source_is_refused_in_plain_words(
    home: HomeApi, task: str
) -> None:
    name = await home.post("/parties", {"name": "a" * 201, "kind": "firm"})
    assert name.status_code == 422, name.text
    assert name.json()["error"]["message"] == "A name has at most 200 characters"
    source = await home.client.put(
        f"/api/v1/home/items/{task}/dates/finish",
        json={"value": "2027-01-04", "source": "a" * 501, "why": WHY},
        auth=home.auth,
    )
    assert source.status_code == 422, source.text
    assert source.json()["error"]["message"] == "A source has at most 500 characters"


# -- People, firms, and places -------------------------------------------------------


async def test_every_picker_of_a_party_and_a_place_is_accepted(home: HomeApi) -> None:
    firm = await home.party("Summit Roofing")
    shed = await home.place("Shed")
    # Last by name, and inside them: what a picker would offer were it not left out.
    crew = await home.party("Wren", kind="person", member_of_id=firm)
    await home.place("Workbench", part_of_id=shed)
    await home.party("Oak Fencing")
    await home.place("Back garden")
    listed = await home.get("/pickers")
    for path, record, count in (
        ("parties", firm, 8),
        ("parties", crew, 9),
        ("places", shed, 4),
    ):
        pickers = dict(_pickers(await home.get(f"/{path}/{record}")))
        assert len(pickers) == count
        for picker in pickers.values():
            for value in _values(picker, listed):
                await _pick(home, record, picker, value)


async def test_another_name_keeps_its_comma(home: HomeApi) -> None:
    firm = await home.party("Oak Fencing")

    async def cell() -> dict[str, Any]:
        fields = (await home.get(f"/parties/{firm}"))["fields"]
        return next(f["cell"] for f in fields if f["key"] == "other_names")

    await _pick(home, firm, (await cell())["picker"], "Oak, Inc.; OF")
    assert (await cell())["text"] == "Oak, Inc.; OF"
    [party] = [p for p in (await read_all())["parties"] if p["id"] == firm]
    assert party["other_names"] == ["Oak, Inc.", "OF"]


async def _change(home: HomeApi, path: str, changes: dict[str, Any]) -> str:
    return await _send(home, "PATCH", path, {"changes": changes, "why": WHY})


async def test_i_undo_my_party_change_and_the_other_person_does_not(
    home: HomeApi, couple: Couple
) -> None:
    firm = await home.party("Summit Roofing", trade="Roofing")
    change = await _change(home, f"/parties/{firm}", {"name": "Summit", "trade": None})
    assert (await _undo(home, change, couple.bob)).status_code == 422
    assert (await _undo(home, change)).json() == {"undone": True}
    read = await home.get(f"/parties/{firm}")
    trade = next(f["cell"]["text"] for f in read["fields"] if f["key"] == "trade")
    assert (read["title"], trade) == ("Summit Roofing", "Roofing")


async def test_i_undo_my_place_change_and_the_other_person_does_not(
    home: HomeApi, couple: Couple
) -> None:
    house, shed = await home.place("House"), await home.place("Shed")
    path = f"/places/{shed}"

    async def read() -> tuple[str, list[str]]:
        place = await home.get(path)
        return place["title"], [c["words"] for c in place["crumbs"]]

    change = await _change(home, path, {"name": "Barn", "part_of_id": house})
    assert await read() == ("Barn", ["House"])
    assert (await _undo(home, change, couple.bob)).status_code == 422
    assert (await _undo(home, change)).json() == {"undone": True}
    assert await read() == ("Shed", [])


# -- Adds ----------------------------------------------------------------------------


NEW = "Something new"


async def _add(
    home: HomeApi, add: dict[str, Any], listed: dict[str, Any]
) -> dict[str, Any]:
    """Make what an Add names, as the page does: its type's route, the values the
    route takes by name, and the rest as fields."""
    values = dict(add["defaults"])
    if ask := add["ask"]:
        choices = ask["choices"] or listed[ask["pickers_key"]]
        values[ask["field"]] = choices[0]["value"]
    match add["type"]:
        case "party":
            path, body = "/parties", {"name": NEW, "kind": values.pop("kind")}
        case "place":
            path, body = "/places", {"name": NEW}
        case kind:
            parent = values.pop("parent_id", None)
            path, body = "/items", {"type": kind, "title": NEW, "parent_id": parent}
    response = await home.post(path, {**body, "fields": values})
    assert response.status_code == 201, f"{add}: {response.text}"
    return response.json()


def _full(add: dict[str, Any]) -> dict[str, Any]:
    """An Add with the parts the read leaves out."""
    asks = (
        {"choices": [], "pickers_key": None, **add["ask"]} if add.get("ask") else None
    )
    return {"defaults": {}, **add, "ask": asks}


async def _adds_land(
    home: HomeApi, path: str, asked: dict[str, str], listed: dict[str, Any]
) -> set[str]:
    """Make what each group of one read adds, and find it in that group of the same
    read. The types made."""
    read = await home.get(path, **asked, limit="500")
    adds = [(g["key"], a) for g in read["groups"] for a in g["adds"]]
    for group, add in adds:
        sent = await _add(home, _full(add), listed)
        assert (sent["change_id"] is None) == (add["type"] in {"party", "place"})
        after = await home.get(path, **asked, limit="500")
        above = {g["key"]: g["parent_key"] for g in after["groups"]}
        at = {r["id"]: r["group_key"] for r in after["rows"]}.get(sent["id"])
        assert at is not None, f"{path} {asked}: {add} does not show"
        assert group in {at, above[at]}, f"{path} {asked}: {add}"
    narrowed = await home.get(path, **asked, q="something")
    assert not any(g["adds"] for g in narrowed["groups"])
    return {a["type"] for _, a in adds}


async def _a_row_for_each_view(home: HomeApi, roof: str, firm: str) -> None:
    """Work for each view, so each has its groups."""
    today = str(household_date())
    waits = {"waiting_on_party_id": firm, "asked_on": today}
    soon = await home.create("task", "Call", roof, doer_party_id=firm, **waits)
    await _set_date(home, soon, today)
    for kind, title, parent in (("task", "Sweep", roof), ("project", "Shed", None)):
        done = await home.create(kind, title, parent)
        await _change(home, f"/items/{done}", {"status": "done"})


async def test_every_add_of_every_list_makes_its_record(
    home: HomeApi, roof: str, task: str
) -> None:
    """Each Add of each list, view, and grouping makes a record that the same read then
    shows, in the group it was added to."""
    ctx = WriteContext(actor=Actor.person(UUID(home.alice_id)), why=WHY)
    phase = await execute_use_case(create_phase, ctx, "Move-in", 0, {})
    await execute_use_case(create_phase, ctx, "Later", 1, {})
    firm = await home.party("Summit Roofing")
    decision = await home.create("decision", "Colour", roof)
    await home.place("Sink", part_of_id=await home.place("Kitchen"))
    await _a_row_for_each_view(home, roof, firm)
    listed = await home.get("/pickers")
    paths: list[tuple[str, dict[str, str]]] = [
        ("tasks", {}),
        ("tasks", {"project": roof}),
        ("tasks", {"party": firm}),
        ("projects", {}),
        ("projects", {"phase": str(phase.id)}),
        ("decisions", {}),
        ("parties", {}),
        ("places", {}),
    ]
    made: set[str] = set()
    silent: set[tuple[str, str]] = set()
    for path, scope in paths:
        controls = (await home.get(f"/{path}", **scope))["controls"]
        for view in controls["views"]:
            first = await home.get(f"/{path}", **scope, view=view["key"])
            adding = False
            for by in first["controls"]["group_bys"]:
                asked = {**scope, "view": view["key"], "group": by["key"]}
                types = await _adds_land(home, f"/{path}", asked, listed)
                adding = adding or bool(types)
                made |= types
            if not adding:
                silent.add((path, view["label"]))
    assert silent == {
        ("tasks", "Next 14 days"),
        ("tasks", "Waiting on others"),
        ("tasks", "By date"),
        ("tasks", "Done"),
        ("projects", "Done"),
        ("decisions", "Decided"),
        ("parties", "Waiting on"),
        ("parties", "With work"),
        ("places", "With work"),
    }
    records = [
        await home.get(path)
        for path in (f"/decisions/{decision}", f"/projects/{roof}", f"/parties/{firm}")
    ]
    for record in records:
        listed_adds = [a for x in record["lists"] for a in x["adds"]]
        for add in (*record["option_adds"], *listed_adds):
            await _add(home, _full(add), listed)
            made.add(add["type"])
    assert made == {"project", "task", "decision", "option", "party", "place"}


async def test_a_records_own_list_adds_to_the_record(home: HomeApi, roof: str) -> None:
    firm = await home.party("Summit Roofing")
    shed = await home.place("Shed")
    task = await home.create("task", "Book a date", roof, doer_party_id=firm)
    await home.post(f"/items/{task}/places", {"place_id": shed})
    ctx = WriteContext(actor=Actor.person(UUID(home.alice_id)), why=WHY)
    phase = await execute_use_case(create_phase, ctx, "Move-in", 0, {})

    async def adds(path: str, **params: str) -> list[dict[str, Any]]:
        read = await home.get(path, **params)
        return [a["defaults"] for g in read["groups"] for a in g["adds"]]

    for group in ("project", "none"):
        [defaults] = await adds("/tasks", party=firm, group=group)
        assert defaults["doer_party_id"] == firm
    assert await adds("/tasks", place=shed) == [], "a new task is at no place"
    [defaults] = await adds("/projects", phase=str(phase.id), group="none")
    assert defaults["phase_id"] == str(phase.id)


async def test_an_added_item_undoes_to_dropped(home: HomeApi, roof: str) -> None:
    body = {"type": "task", "title": "Order tiles", "parent_id": roof}
    made = (await home.post("/items", body)).json()
    assert (await _undo(home, made["change_id"])).json() == {"undone": True}
    assert (await home.items())[made["id"]]["status"] == "dropped"
