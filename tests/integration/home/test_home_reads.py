"""v1.20.1: the Home reads, one per page, each worded on the server."""

from datetime import UTC, datetime, timedelta
import re
from typing import Any
from uuid import UUID, uuid4

from httpx import Response
import pytest

from src.application.runner import execute_use_case
from src.application.use_cases._shared.home_writes import Actor, WriteContext
from src.application.use_cases._shared.household_clock import household_date
from src.application.use_cases.home.items import update_item
from src.application.use_cases.home.records import create_phase
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from tests.fixtures.factories import make_agent_change
from tests.integration.home._home import HomeApi
from tests.integration.home.test_agent_face import _capture, mcp_app
from tests.integration.home.test_agent_phases import SAID, _world

LONG = (
    "Ask the city whether the back-steps handrail needs its own permit or can ride "
    "on the roof permit"
)


async def _get(home: HomeApi, path: str, **params: Any) -> Response:
    return await home.client.get(f"/api/v1/home{path}", params=params, auth=home.auth)


async def _ok(home: HomeApi, path: str, **params: Any) -> dict[str, Any]:
    response = await _get(home, path, **params)
    assert response.status_code == 200, response.text
    return response.json()


async def _phase(home: HomeApi, name: str, position: int, **fields: object) -> str:
    ctx = WriteContext(actor=Actor.person(UUID(home.alice_id)), why="plan")
    phase = await execute_use_case(create_phase, ctx, name, position, fields)
    return str(phase.id)


async def _party(home: HomeApi, name: str, kind: str = "firm", **fields: object) -> str:
    response = await home.post(
        "/parties", {"name": name, "kind": kind, "fields": fields}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _place(home: HomeApi, name: str, **fields: object) -> str:
    response = await home.post("/places", {"name": name, "fields": fields})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _rows(read: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The rows by their title's words."""
    return {r["cells"]["title"]["text"]: r for r in read["rows"]}


def _cell(row: dict[str, Any], key: str) -> dict[str, Any]:
    return row["cells"].get(key, {})


class House:
    """Alice's household: a phase now, a project in it with three steps (one late,
    one waiting on a firm at a place inside the kitchen, one with a long title and
    no doer), a decision with two options, a party and a place."""

    def __init__(self, home: HomeApi) -> None:
        self.home = home
        self.ids: dict[str, str] = {}

    async def build(self) -> House:
        home, today = self.home, household_date()
        self.ids["Move-in"] = await _phase(
            home,
            "Move-in",
            1,
            starts_on=today - timedelta(days=3),
            ends_on=today + timedelta(days=40),
        )
        self.ids["Summit Roofing"] = await _party(
            home, "Summit Roofing", trade="Roofing"
        )
        self.ids["Kitchen"] = await _place(home, "Kitchen")
        self.ids["Sink"] = await _place(home, "Sink", part_of_id=self.ids["Kitchen"])
        roof = await home.create(
            "project", "Roof", priority="must", phase_id=self.ids["Move-in"]
        )
        self.ids["Roof"] = roof
        self.ids["Book a start date"] = await home.create(
            "task",
            "Book a start date",
            roof,
            doer_party_id=self.ids["Summit Roofing"],
            position=0,
        )
        await home.set_date(
            self.ids["Book a start date"], "finish", str(today - timedelta(days=2))
        )
        self.ids["Fix the drip"] = await home.create(
            "task",
            "Fix the drip",
            roof,
            waiting_on_party_id=self.ids["Summit Roofing"],
            asked_on=str(today - timedelta(days=1)),
            position=1,
        )
        placed = await home.post(
            f"/items/{self.ids['Fix the drip']}/places", {"place_id": self.ids["Sink"]}
        )
        assert placed.status_code == 201, placed.text
        self.ids[LONG] = await home.create("task", LONG, roof, position=2)
        self.ids["Colour"] = await home.create("decision", "Colour", roof, pick="one")
        for option in ("White", "Grey"):
            self.ids[option] = await home.create("option", option, self.ids["Colour"])
        return self


@pytest.fixture
async def house(home: HomeApi) -> House:
    return await House(home).build()


# -- Lists ---------------------------------------------------------------------------


async def test_tasks_read_in_rows_and_cells_worded_on_the_server(house: House) -> None:
    read = await _ok(house.home, "/tasks")
    assert (read["view"], read["sort"], read["group"], read["is_order"]) == (
        "open",
        "order",
        "project",
        True,
    )
    assert read["total"] == 3
    [group] = read["groups"]
    assert (group["label"], group["count"], group["color"]) == ("Roof", 3, "chart-0")
    assert group["meta"] == "Move-in · Must · 1 late"
    assert group["add_label"] == "Add task"
    assert group["add_defaults"] == {"parent_id": house.ids["Roof"]}
    rows = _rows(read)
    late = rows["Book a start date"]
    assert (_cell(late, "status")["text"], _cell(late, "status")["tone"]) == (
        "Late",
        "destructive",
    )
    assert _cell(late, "due")["tone"] == "destructive"
    assert "detail" not in _cell(late, "due"), "the status says Late"
    assert _cell(late, "who")["text"] == "Summit Roofing"
    assert _cell(late, "who")["detail"] == "Roofing"
    assert _cell(late, "who")["avatar"] == {"initials": "S", "tone": "firm"}
    assert late["can_complete"] is True
    assert late["ref"].startswith("W-")
    waiting = rows["Fix the drip"]
    assert _cell(waiting, "waits")["link"] == {
        "kind": "party",
        "id": house.ids["Summit Roofing"],
    }
    assert _cell(waiting, "waits")["detail"].startswith("asked ")
    assert _cell(waiting, "place")["text"] == "Sink"
    assert _cell(waiting, "phase")["text"] == "Move-in"


async def test_a_long_title_and_a_missing_value(house: House) -> None:
    row = _rows(await _ok(house.home, "/tasks"))[LONG]
    assert _cell(row, "title")["text"] == LONG
    assert "title" not in _cell(row, "title"), "the full words are the text"
    assert _cell(row, "who")["text"] == "Nobody yet"
    assert _cell(row, "who")["editable"] is True
    assert _cell(row, "who")["picker"]["pickers_key"] == "parties"
    assert "place" not in row["cells"]
    due = _cell(row, "due")
    assert due["picker"]["write"] == {"route": "item_date", "date_kind": "finish"}
    assert (due["picker"]["why_required"], due["picker"]["source_required"]) == (
        True,
        True,
    )


async def test_a_status_takes_only_the_statuses_a_write_takes(house: House) -> None:
    row = _rows(await _ok(house.home, "/tasks"))["Fix the drip"]
    picker = _cell(row, "status")["picker"]
    assert picker["write"]["field"] == "status"
    assert [c["value"] for c in picker["choices"]] == [
        "open",
        "proposed",
        "on_hold",
        "done",
        "dropped",
    ]


async def test_filters_views_and_paging(house: House) -> None:
    home = house.home
    waiting = await _ok(home, "/tasks", view="waiting")
    assert [r["cells"]["title"]["text"] for r in waiting["rows"]] == ["Fix the drip"]
    assert waiting["groups"][0]["label"] == "Summit Roofing"
    late = await _ok(home, "/tasks", filter=["dates:late"])
    assert list(_rows(late)) == ["Book a start date"]
    dates = next(f for f in late["controls"]["filters"] if f["key"] == "dates")
    assert dates["active"] == ["late"]
    nobody = await _ok(home, "/tasks", filter=["who:none"])
    assert list(_rows(nobody)) == ["Fix the drip", LONG]
    page = await _ok(home, "/tasks", limit=2)
    assert len(page["rows"]) == 2
    assert page["groups"][0]["count"] == 3
    rest = await _ok(home, "/tasks", limit=2, cursor=page["next_cursor"])
    assert len(rest["rows"]) == 1
    assert rest["next_cursor"] is None
    searched = await _ok(home, "/tasks", q="zzz")
    assert searched["empty"] == {"title": "No matches"}


async def test_a_projects_steps_come_in_position_order(house: House) -> None:
    read = await _ok(house.home, "/tasks", project=house.ids["Roof"])
    assert [r["cells"]["title"]["text"] for r in read["rows"]] == [
        "Book a start date",
        "Fix the drip",
        LONG,
        "Colour",
    ]
    assert [r.get("position") for r in read["rows"]] == [0, 1, 2, None]


async def test_a_partys_and_a_places_work(house: House) -> None:
    party = await _ok(house.home, "/tasks", party=house.ids["Summit Roofing"])
    assert set(_rows(party)) == {"Book a start date", "Fix the drip"}
    place = await _ok(house.home, "/tasks", place=house.ids["Kitchen"])
    assert list(_rows(place)) == ["Fix the drip"]


async def test_by_date_groups_in_date_buckets(house: House) -> None:
    read = await _ok(house.home, "/tasks", view="by_date")
    assert [(g["key"], g["count"]) for g in read["groups"]] == [
        ("late", 1),
        ("no_date", 2),
    ]
    assert read["groups"][1]["folded"] is True
    assert [g["key"] for g in read["controls"]["group_bys"]] == ["date"]


async def test_projects_group_by_phase_with_empty_groups(house: House) -> None:
    read = await _ok(house.home, "/projects")
    assert [(g["label"], g["count"], g["is_now"]) for g in read["groups"]] == [
        ("Move-in", 1, True),
    ]
    row = _rows(read)["Roof"]
    assert _cell(row, "priority")["text"] == "Must"
    assert _cell(row, "health")["text"] == "Late"
    assert _cell(row, "waits")["text"] == "Book a start date"
    in_phase = await _ok(house.home, "/projects", phase=house.ids["Move-in"])
    assert list(_rows(in_phase)) == ["Roof"]


async def test_decisions_name_who_decides(house: House) -> None:
    read = await _ok(house.home, "/decisions")
    row = _rows(read)["Colour"]
    assert _cell(row, "who")["text"] == "Either of us"
    assert _cell(row, "status")["text"] == "To decide"
    decided = await _ok(house.home, "/decisions", view="decided")
    assert decided["rows"] == []
    assert decided["empty"] == {"title": "No decisions made"}


async def test_parties_and_places(house: House) -> None:
    parties = await _ok(house.home, "/parties")
    row = _rows(parties)["Summit Roofing"]
    assert _cell(row, "open_work")["value"] == 2
    assert _cell(row, "trade")["text"] == "Roofing"
    assert [g["label"] for g in parties["groups"]] == ["Firms"]
    places = await _ok(house.home, "/places")
    rows = _rows(places)
    assert _cell(rows["Kitchen"], "open_work")["value"] == 1
    assert rows["Sink"]["group_key"] == house.ids["Kitchen"]


async def test_captures_offer_file_dismiss_and_undo(house: House) -> None:
    home = house.home
    filed = await _capture(home.client, home.auth, home.alice_id, "Gutters?")
    await _capture(home.client, home.auth, home.bob_id, "Ladder")
    to_file = await _ok(home, "/captures")
    assert [(g["label"], g["folded"]) for g in to_file["groups"]] == [
        ("Alice", False),
        ("Bob", True),
    ]
    row = _rows(to_file)["Gutters?"]
    assert [a["key"] for a in _cell(row, "actions")["actions"]] == ["file", "dismiss"]
    done = await home.post(
        f"/captures/{filed}/file",
        {"title": "Clean the gutters", "parent_id": house.ids["Roof"]},
    )
    assert done.status_code == 201, done.text
    filed_view = await _ok(home, "/captures", view="filed")
    row = _rows(filed_view)["Gutters?"]
    [undo] = _cell(row, "actions")["actions"]
    assert undo["key"] == "undo"
    assert _cell(row, "filed_onto")["text"] == "Clean the gutters"
    assert _cell(row, "handled")["text"].startswith("Alice · ")


async def test_an_empty_kind_says_so(home: HomeApi) -> None:
    read = await _ok(home, "/tasks")
    assert (read["rows"], read["total"]) == ([], 0)
    assert read["empty"] == {"title": "No open tasks"}
    review = await _ok(home, "/review")
    assert review["rows"] == []
    assert review["total"] is None


@pytest.mark.parametrize(
    ("path", "params"),
    [
        ("/tasks", {"view": "later"}),
        ("/tasks", {"filter": "size:big"}),
        ("/tasks", {"filter": "who"}),
        ("/tasks", {"phase": str(uuid4())}),
        ("/review", {"cursor": "soon"}),
    ],
)
async def test_a_query_the_list_does_not_take_is_refused(
    home: HomeApi, path: str, params: dict[str, str]
) -> None:
    response = await _get(home, path, **params)
    assert response.status_code == 422, response.text


async def test_a_scope_that_names_no_record_is_not_found(home: HomeApi) -> None:
    response = await _get(home, "/tasks", project=str(uuid4()))
    assert response.status_code == 404, response.text


_SORTABLE = {
    "tasks": {"title", "status", "who", "due", "changed", "closed"},
    "projects": {"title", "due", "progress", "health", "closed"},
    "decisions": {"title", "due", "waiting_work", "decided"},
    "parties": {"title", "open_work"},
    "places": {"title", "open_work"},
    "captures": {"handled"},
    "review": set[str](),
}


@pytest.mark.parametrize("kind", list(_SORTABLE))
async def test_a_column_is_sortable_exactly_when_its_key_is_a_sort(
    home: HomeApi, kind: str
) -> None:
    first = await _ok(home, f"/{kind}")
    sortable: set[str] = set()
    for view in first["controls"]["views"]:
        read = await _ok(home, f"/{kind}", view=view["key"])
        sorts = {s["key"] for s in read["controls"]["sorts"]}
        for column in read["columns"]:
            assert column["sortable"] == (column["key"] in sorts), (view, column)
            sortable |= {column["key"]} if column["sortable"] else set()
    assert sortable == _SORTABLE[kind]


# -- The outline, records, and the pages' reads ------------------------------------


async def test_the_outline_nests_priorities_under_phases(house: House) -> None:
    read = await _ok(house.home, "/outline")
    groups = {(g["key"], g["parent_key"]): g for g in read["groups"]}
    phase = groups[house.ids["Move-in"], None]
    assert (phase["label"], phase["count"], phase["is_now"]) == ("Move-in", 1, True)
    must = groups[f"{house.ids['Move-in']}/must", house.ids["Move-in"]]
    assert (must["label"], must["count"]) == ("Must", 1)
    assert must["add_defaults"] == {
        "priority": "must",
        "phase_id": house.ids["Move-in"],
    }
    assert groups[f"{house.ids['Move-in']}/wont", house.ids["Move-in"]]["count"] == 0
    [row] = read["rows"]
    assert row["group_key"] == f"{house.ids['Move-in']}/must"
    assert row["has_children"] is True
    assert {"next", "health", "title"} <= row["cells"].keys()


async def test_a_tasks_record(house: House) -> None:
    record = await _ok(house.home, f"/tasks/{house.ids['Fix the drip']}")
    assert [c["words"] for c in record["crumbs"]] == ["Roof"]
    assert record["status"]["text"] == "Waiting"
    chased = next(a for a in record["actions"] if a["key"] == "chased")
    assert chased["defaults"] == {"asked_on": household_date().isoformat()}
    assert record["form"]["form_kind"] == "item"
    assert record["form"]["waiting_on_party_id"] == house.ids["Summit Roofing"]
    [place] = record["places"]
    assert (place["title"], place["link"]["id"]) == ("Sink", house.ids["Sink"])
    assert record["history_count"] >= 1


async def test_a_decisions_record_has_its_options_and_tree(house: House) -> None:
    record = await _ok(house.home, f"/decisions/{house.ids['Colour']}")
    assert record["pick"] == {"value": "one", "label": "One"}
    assert [o["title"] for o in record["options"]] == ["White", "Grey"]
    assert not any(o.get("actions") for o in record["options"]), "none is proposed"
    assert {n["title"] for n in record["tree"]["nodes"]} == {"Colour", "White", "Grey"}
    assert record["actions"][0]["key"] == "choose"


async def test_a_projects_record_lists_its_steps(house: House) -> None:
    record = await _ok(house.home, f"/projects/{house.ids['Roof']}")
    steps = next(x for x in record["lists"] if x["key"] == "steps")
    assert [e["title"] for e in steps["entries"]][:3] == [
        "Book a start date",
        "Fix the drip",
        LONG,
    ]


async def test_a_partys_and_a_places_record(house: House) -> None:
    party = await _ok(house.home, f"/parties/{house.ids['Summit Roofing']}")
    assert party["form"]["form_kind"] == "party"
    assert party["form"]["trade"] == "Roofing"
    work = next(x for x in party["lists"] if x["key"] == house.ids["Roof"])
    assert [e["title"] for e in work["entries"]] == [
        "Book a start date",
        "Fix the drip",
    ]
    place = await _ok(house.home, f"/places/{house.ids['Sink']}")
    assert [c["words"] for c in place["crumbs"]] == ["Kitchen"]
    assert place["form"]["part_of_id"] == house.ids["Kitchen"]
    phase = await _ok(house.home, f"/phases/{house.ids['Move-in']}")
    assert phase["status"]["text"] == "Now"


@pytest.mark.parametrize("kind", ["tasks", "projects", "parties", "places", "phases"])
async def test_a_record_of_another_kind_or_none_is_not_found(
    house: House, kind: str
) -> None:
    for record_id in (house.ids["Colour"], str(uuid4())):
        response = await _get(house.home, f"/{kind}/{record_id}")
        assert response.status_code == 404, response.text


async def test_needs_you_and_the_counts_agree(house: House) -> None:
    needs = await _ok(house.home, "/needs-you")
    sections = {s["key"]: s for s in needs["sections"]}
    to_do = sections["to_do"]
    titles = [r["cells"]["title"]["text"] for r in to_do["rows"]]
    assert "Book a start date" in titles
    late = to_do["rows"][titles.index("Book a start date")]
    assert "why" not in late["cells"], "When and Status say it"
    assert [c["key"] for c in needs["columns"]][:3] == ["check", "title", "status"]
    counts = {c["page"]: c for c in await _ok(house.home, "/counts")}
    assert list(counts) == [
        "needs_you",
        "projects",
        "tasks",
        "decisions",
        "people",
        "places",
        "captures",
        "review",
    ]
    decide = sections.get("to_decide", {"count": 0})["count"]
    assert counts["needs_you"]["count"] == to_do["count"] + decide
    assert counts["tasks"] == {"page": "tasks", "count": None, "attention": False}


async def test_pickers_offer_each_choice(house: House) -> None:
    pickers = await _ok(house.home, "/pickers")
    assert [p["label"] for p in pickers["people"]] == ["Alice", "Bob"]
    [party] = pickers["parties"]
    assert (party["label"], party["kind"], party["detail"]) == (
        "Summit Roofing",
        "firm",
        "Roofing",
    )
    assert {p["label"] for p in pickers["places"]} == {"Kitchen", "Sink"}
    assert [p["label"] for p in pickers["projects"]] == ["Roof"]
    assert [p["color"] for p in pickers["phases"]] == ["chart-0"]
    assert [p["value"] for p in pickers["priorities"]] == [
        "must",
        "should",
        "could",
        "wont",
    ]
    items = {p["label"]: p for p in pickers["items"]}
    assert {"White", "Grey"}.isdisjoint(items), "no option"
    assert (items["Roof"]["detail"], items["Colour"]["detail"]) == (None, "Roof")
    assert items["Colour"]["kind"] == "decision"


async def test_the_summary_is_the_needs_you_count_and_its_lead(house: House) -> None:
    summary = await _ok(house.home, "/summary")
    needs = await _ok(house.home, "/needs-you")
    to_do = next(s for s in needs["sections"] if s["key"] == "to_do")
    assert summary["needs_you"] == to_do["count"]
    assert summary["lead"]["title"] == to_do["rows"][0]["cells"]["title"]["text"]


async def test_the_old_project_page_moved_under_page(house: House) -> None:
    page = await _ok(house.home, f"/projects/{house.ids['Roof']}/page")
    assert page["project"]["title"] == "Roof"


# -- Agent changes ------------------------------------------------------------------


async def test_the_review_pages_agent_writes_newest_first() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        for n in range(3):
            await w.call(
                "update_item",
                item=w.refs["Set posts"],
                changes={"lead_time_days": n + 1},
                **SAID,
            )
        first = (
            await client.get("/api/v1/home/review", params={"limit": 2}, auth=w.auth)
        ).json()
        assert len(first["rows"]) == 2
        assert first["rows"][0]["cells"]["what"]["text"] == "Lead time (days): 2 → 3"
        assert [a["key"] for a in first["rows"][0]["cells"]["actions"]["actions"]] == [
            "undo"
        ]
        assert "actions" not in first["rows"][1]["cells"], "Now shows the change"
        assert first["rows"][1]["cells"]["now"]["text"] == "3"
        assert first["next_cursor"] is not None
        rest = (
            await client.get(
                "/api/v1/home/review",
                params={"limit": 2, "cursor": first["next_cursor"]},
                auth=w.auth,
            )
        ).json()
        assert [r["cells"]["what"]["text"] for r in rest["rows"]] == [
            "Lead time (days): 1"
        ]
        assert rest["next_cursor"] is None
        counts = {
            c["page"]: c
            for c in (await client.get("/api/v1/home/counts", auth=w.auth)).json()
        }
        assert counts["review"] == {"page": "review", "count": None, "attention": False}
        needs = (await client.get("/api/v1/home/needs-you", auth=w.auth)).json()
        agent = next(s for s in needs["sections"] if s["key"] == "agent_changes")
        assert agent["count"] == 3
        assert len(agent["rows"]) == 3


@pytest.mark.parametrize(
    "path", ["/held", f"/review/{uuid4()}", f"/captures/{uuid4()}"]
)
async def test_a_path_that_names_no_kind_is_not_found(home: HomeApi, path: str) -> None:
    response = await _get(home, path)
    assert response.status_code == 404, response.text


async def test_a_progress_cell_carries_its_bar_apart_from_its_value(
    house: House,
) -> None:
    done = await house.home.client.patch(
        f"/api/v1/home/items/{house.ids[LONG]}",
        json={"why": "Asked the city", "changes": {"status": "done"}},
        auth=house.home.auth,
    )
    assert done.status_code == 200, done.text
    row = _rows(await _ok(house.home, "/projects"))["Roof"]
    progress = _cell(row, "progress")
    assert progress["text"] == "1/3"
    assert progress["progress"] == {
        "done": 1,
        "total": 3,
        "percent": 33,
        "words": "1/3",
    }
    assert "value" not in progress


# -- The wire agrees with the schema ------------------------------------------------


def _check(schemas: dict[str, Any], schema: dict[str, Any], data: Any, at: str) -> None:
    """Every field the schema calls required is in ``data``, all the way down."""
    if "$ref" in schema:
        name = schema["$ref"].rsplit("/", 1)[1]
        _check(schemas, schemas[name], data, f"{at}<{name}>")
        return
    if "oneOf" in schema and "discriminator" in schema:
        mapping = schema["discriminator"]["mapping"]
        field = schema["discriminator"]["propertyName"]
        assert field in data, f"{at}: no {field}"
        _check(schemas, {"$ref": mapping[data[field]]}, data, at)
        return
    if "anyOf" in schema:
        variants = [v for v in schema["anyOf"] if v.get("type") != "null"]
        if data is not None and len(variants) == 1:
            _check(schemas, variants[0], data, at)
        for variant in variants if data is not None and len(variants) > 1 else ():
            if "oneOf" in variant:
                _check(schemas, variant, data, at)
        return
    if isinstance(data, dict):
        for key in schema.get("required", []):
            assert key in data, f"{at}: no {key}"
        for key, value in data.items():
            inner = schema.get("properties", {}).get(key) or schema.get(
                "additionalProperties"
            )
            if isinstance(inner, dict):
                _check(schemas, inner, value, f"{at}.{key}")
    elif isinstance(data, list) and "items" in schema:
        for n, value in enumerate(data):
            _check(schemas, schema["items"], value, f"{at}[{n}]")


async def test_each_read_sends_every_field_its_schema_requires(house: House) -> None:
    home = house.home
    await _capture(home.client, home.auth, home.alice_id, "Gutters?")
    openapi = (await home.client.get("/api/openapi.json")).json()
    schemas = openapi["components"]["schemas"]
    for path, schema in [
        ("/tasks", "ListResponse"),
        ("/projects", "ListResponse"),
        ("/decisions", "ListResponse"),
        ("/parties", "ListResponse"),
        ("/places", "ListResponse"),
        ("/captures", "ListResponse"),
        ("/review", "ListResponse"),
        ("/outline", "OutlineResponse"),
        ("/needs-you", "NeedsYouResponse"),
        ("/pickers", "PickersResponse"),
        (f"/tasks/{house.ids['Fix the drip']}", "RecordResponse"),
        (f"/decisions/{house.ids['Colour']}", "RecordResponse"),
        (f"/parties/{house.ids['Summit Roofing']}", "RecordResponse"),
        (f"/places/{house.ids['Sink']}", "RecordResponse"),
        (f"/phases/{house.ids['Move-in']}", "RecordResponse"),
    ]:
        _check(schemas, schemas[schema], await _ok(home, path), path)


async def test_a_records_form_names_its_kind(house: House) -> None:
    for path, kind in [
        (f"/tasks/{house.ids['Fix the drip']}", "item"),
        (f"/parties/{house.ids['Summit Roofing']}", "party"),
        (f"/places/{house.ids['Sink']}", "place"),
    ]:
        assert (await _ok(house.home, path))["form"]["form_kind"] == kind


async def test_outline_rows_come_in_group_order(house: House) -> None:
    home = house.home
    phase = house.ids["Move-in"]
    await home.create("project", "Shed", priority="could", phase_id=phase)
    await home.create("project", "Gate", priority="should", phase_id=phase)
    read = await _ok(home, "/outline")
    order = [g["key"] for g in read["groups"]]
    keys = [r["group_key"] for r in read["rows"]]
    assert keys == sorted(keys, key=order.index)
    assert [r["cells"]["title"]["text"] for r in read["rows"]] == [
        "Roof",
        "Gate",
        "Shed",
    ]


async def test_a_needs_you_section_counts_the_rows_the_search_keeps(
    house: House,
) -> None:
    whole = await _ok(house.home, "/needs-you")
    searched = await _ok(house.home, "/needs-you", q="start date")
    for section in searched["sections"]:
        assert section["count"] == len(section["rows"]), section["key"]
    assert sum(s["count"] for s in searched["sections"]) < sum(
        s["count"] for s in whole["sections"]
    )


async def test_only_a_proposed_option_is_answered(house: House) -> None:
    home = house.home
    await home.create("option", "Green", house.ids["Colour"], status="proposed")
    record = await _ok(home, f"/decisions/{house.ids['Colour']}")
    assert {
        o["title"]: [a["key"] for a in o["actions"]] for o in record["options"]
    } == {"White": [], "Grey": [], "Green": ["yes", "no"]}


async def test_a_record_leads_with_what_the_circle_cannot_do(house: House) -> None:
    record = await _ok(house.home, f"/tasks/{house.ids[LONG]}")
    keys = [a["key"] for a in record["actions"]]
    assert "done" not in keys
    assert not any(a["primary"] for a in record["actions"])


# -- Review findings ----------------------------------------------------------------


async def test_a_record_reads_a_title_longer_than_a_form_takes(house: House) -> None:
    ctx = WriteContext(actor=Actor.person(UUID(house.home.alice_id)), why="chat")
    title = "A very long title " * 25
    await execute_use_case(
        update_item, ctx, UUID(house.ids["Fix the drip"]), {"title": title}
    )
    record = await _ok(house.home, f"/tasks/{house.ids['Fix the drip']}")
    assert record["form"]["title"] == title


async def test_a_review_cursor_without_an_offset_is_refused(home: HomeApi) -> None:
    response = await _get(home, "/review", cursor="2026-12-18T10:00:00~0")
    assert response.status_code == 422, response.text


@pytest.mark.parametrize("cursor", ["²", "9" * 5000])
async def test_a_list_cursor_that_names_no_place_is_refused(
    home: HomeApi, cursor: str
) -> None:
    response = await _get(home, "/tasks", cursor=cursor)
    assert response.status_code == 422, response.text


async def test_review_pages_show_each_write_of_one_instant_once() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await w.add("Barn", "project", owner=w.bob)
        await w.add("Paint the barn", "task", "Barn")
        await w.call(
            "apply_batch",
            changes=[
                {"kind": "update_item", "item": w.refs[title], "position": n}
                for n, title in enumerate(("Set posts", "Paint the barn", "Hang rails"))
            ],
            **SAID,
        )
        seen: list[str] = []
        cursor = None
        for _ in range(4):
            params = {"limit": 1} | ({"cursor": cursor} if cursor else {})
            page = (
                await client.get("/api/v1/home/review", params=params, auth=w.auth)
            ).json()
            seen += [r["cells"]["title"]["text"] for r in page["rows"]]
            cursor = page["next_cursor"]
            if cursor is None:
                break
        assert sorted(seen) == ["Hang rails", "Set posts"]


async def test_needs_you_offers_no_undo_for_a_party_an_agent_added() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        await w.call("set_party", name="Oak Fence Co", kind="firm", **SAID)
        needs = (await client.get("/api/v1/home/needs-you", auth=w.auth)).json()
        agent = next(s for s in needs["sections"] if s["key"] == "agent_changes")
        [row] = agent["rows"]
        actions = row["cells"].get("actions") or {}
        assert not (actions.get("text"))
        assert not (actions.get("actions"))
        assert agent["more"] is None


async def test_a_phases_progress_leaves_out_work_behind_a_pending_choice(
    house: House,
) -> None:
    await house.home.create("task", "Buy white paint", house.ids["White"])
    await _patch(house.home, house.ids[LONG], status="done")
    read = await _ok(house.home, "/outline")
    phase = next(g for g in read["groups"] if g["key"] == house.ids["Move-in"])
    assert (phase["progress"]["done"], phase["progress"]["total"]) == (1, 3)


async def test_needs_you_counts_the_decisions_to_make_now(house: House) -> None:
    home = house.home
    blocked = await home.create(
        "decision", "Gutter colour", house.ids["Roof"], pick="one"
    )
    added = await home.add_blocker(blocked, house.ids["Fix the drip"])
    assert added.status_code == 201, added.text
    needs = await _ok(home, "/needs-you")
    to_decide = next(s for s in needs["sections"] if s["key"] == "to_decide")
    assert to_decide["count"] == 1
    assert [r["cells"]["title"]["text"] for r in to_decide["rows"]] == ["Colour"]
    assert to_decide["meta"] == "1 more waits on other items"


async def test_needs_you_refuses_a_search_past_its_length(home: HomeApi) -> None:
    response = await _get(home, "/needs-you", q="x" * 201)
    assert response.status_code == 422, response.text


async def test_a_list_refuses_a_parameter_it_does_not_name(home: HomeApi) -> None:
    response = await _get(home, "/tasks", veiw="mine")
    assert response.status_code == 422, response.text


async def test_a_done_tasks_passed_dates_are_not_late(house: House) -> None:
    home = house.home
    task = house.ids["Book a start date"]
    done = await home.client.patch(
        f"/api/v1/home/items/{task}",
        json={
            "why": "Booked",
            "changes": {
                "status": "done",
                "expect_by": str(household_date() - timedelta(days=1)),
            },
        },
        auth=home.auth,
    )
    assert done.status_code == 200, done.text
    record = await _ok(home, f"/tasks/{task}")
    fields = {f["key"]: f["cell"] for f in record["fields"]}
    assert fields["expect_by"]["tone"] is None
    late = await _ok(home, "/tasks", view="done", filter=["dates:late"])
    assert late["rows"] == []


async def test_work_under_a_dropped_option_does_not_wait_on_a_choice(
    house: House,
) -> None:
    home = house.home
    chosen = await home.choose(house.ids["Colour"], house.ids["White"])
    assert chosen.status_code == 200, chosen.text
    work = await home.create("task", "Paint it grey", house.ids["Grey"])
    record = await _ok(home, f"/tasks/{work}")
    assert record["status"]["text"] == "Option not chosen"


async def test_an_owner_names_where_it_comes_from(house: House) -> None:
    record = await _ok(house.home, f"/options/{house.ids['White']}")
    owner = next(f["cell"] for f in record["fields"] if f["key"] == "owner")
    assert owner["detail"] == "from the decision"


async def test_a_partys_waits_names_the_item_with_its_own_ask(house: House) -> None:
    home = house.home
    asked = str(household_date() - timedelta(days=9))
    await home.create(
        "task",
        "Quote the gutters",
        house.ids["Roof"],
        waiting_on_party_id=house.ids["Summit Roofing"],
        asked_on=asked,
    )
    row = _rows(await _ok(home, "/parties"))["Summit Roofing"]
    waits = _cell(row, "waits")
    assert waits["text"] == "Quote the gutters"
    assert waits["detail"].startswith("asked ")


async def test_needs_yous_more_opens_agent_changes() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        for n in range(6):
            await w.call(
                "update_item",
                item=w.refs["Set posts"],
                changes={"lead_time_days": n + 1},
                **SAID,
            )
        needs = (await client.get("/api/v1/home/needs-you", auth=w.auth)).json()
        agent = next(s for s in needs["sections"] if s["key"] == "agent_changes")
        assert (agent["more"]["label"], agent["more"]["list"]) == ("See all", "review")


async def test_by_date_puts_a_proposed_tasks_passed_date_under_late(
    house: House,
) -> None:
    home = house.home
    task = await home.create(
        "task", "Ask about skylights", house.ids["Roof"], status="proposed"
    )
    await home.set_date(task, "finish", str(household_date() - timedelta(days=3)))
    read = await _ok(home, "/tasks", view="by_date")
    assert _rows(read)["Ask about skylights"]["group_key"] == "late"


# -- v1.20.2: the reads the new pages draw ------------------------------------------


async def _patch(home: HomeApi, item: str, **changes: object) -> None:
    response = await home.client.patch(
        f"/api/v1/home/items/{item}",
        json={"why": "plan", "changes": changes},
        auth=home.auth,
    )
    assert response.status_code == 200, response.text


async def test_projects_list_keys_who_and_due_and_three_views(house: House) -> None:
    home = house.home
    target = household_date() + timedelta(days=30)
    await _patch(home, house.ids["Roof"], target=str(target))
    read = await _ok(home, "/projects")
    assert [v["key"] for v in read["controls"]["views"]] == ["open", "mine", "done"]
    keys = {c["key"] for c in read["columns"]}
    assert {"who", "due"} <= keys
    assert not {"owner", "target"} & keys
    assert [s["key"] for s in read["controls"]["sorts"]] == [
        "order",
        "title",
        "due",
        "progress",
        "health",
    ]
    assert [g["key"] for g in read["controls"]["group_bys"]] == [
        "phase",
        "priority",
        "status",
        "who",
        "health",
        "none",
    ]
    row = _rows(read)["Roof"]
    assert _cell(row, "who")["text"] == "Alice"
    assert _cell(row, "due")["value"] == str(target)
    assert "detail" not in _cell(row, "title")
    assert [c["key"] for c in read["columns"] if c["grouped"]] == ["phase"]
    by_due = await _ok(home, "/projects", sort="due", filter=[f"who:{home.alice_id}"])
    assert by_due["sorted_words"] == "Sorted by Due"
    assert list(_rows(by_due)) == ["Roof"]


async def _run_of_ten(client: Any) -> Any:
    """Alice's world, with ten of her tasks moved by one agent batch: one run."""
    w = await _world(client)
    steps = ["Set posts", "Hang rails", "Level the base"]
    for n in range(7):
        await w.add(f"Step {n}", "task", "Gate")
        steps.append(f"Step {n}")
    out = await w.call(
        "apply_batch",
        changes=[
            {"kind": "update_item", "item": w.refs[step], "position": n}
            for n, step in enumerate(steps)
        ],
        **SAID,
    )
    assert "error" not in out, out
    return w


async def test_review_run_group_label_has_no_count() -> None:
    async with mcp_app() as client:
        w = await _run_of_ten(client)
        review = (await client.get("/api/v1/home/review", auth=w.auth)).json()
        [run] = [g for g in review["groups"] if g["key"].startswith("run:")]
        assert (run["label"], run["count"], run["folded"]) == (
            SAID["why"],
            10,
            True,
        )
        assert [v["label"] for v in review["controls"]["views"]] == ["Mine", "All"]
        assert [s["key"] for s in review["controls"]["sorts"]] == ["newest"]
        labels = {c["key"]: c["label"] for c in review["columns"]}
        assert labels["what"] == "Change"


async def test_needs_you_run_row_links_to_its_review_group() -> None:
    async with mcp_app() as client:
        w = await _run_of_ten(client)
        review = (await client.get("/api/v1/home/review", auth=w.auth)).json()
        [group] = [g["key"] for g in review["groups"] if g["key"].startswith("run:")]
        needs = (await client.get("/api/v1/home/needs-you", auth=w.auth)).json()
        agent = next(s for s in needs["sections"] if s["key"] == "agent_changes")
        [row] = agent["rows"]
        assert row["type"] == "run"
        assert row["link"]["kind"] == "review"
        assert row["link"]["group"] == group
        assert row["cells"]["title"]["text"] == SAID["why"]
        assert row["cells"]["why"]["text"] == "10 changes"
        assert "actions" not in row["cells"]


async def test_needs_you_run_key_matches_review_when_run_starts_before_the_window(
    home: HomeApi,
) -> None:
    project = await home.create("project", "Fence")
    tasks = [await home.create("task", f"Post {n}", project) for n in range(14)]
    start = datetime.now(UTC) - timedelta(days=7, minutes=6)

    async def seed(uow: UnitOfWorkProtocol) -> None:
        await uow.changes.add_batch([
            make_agent_change(
                at=start + timedelta(minutes=2 * n),
                record_id=UUID(task),
                field="lead_time_days",
                new_value="3",
                why="Set the lead times",
                for_person_id=UUID(home.alice_id),
            )
            for n, task in enumerate(tasks)
        ])
        await uow.commit()

    await execute_use_case(seed)
    needs = await _ok(home, "/needs-you")
    agent = next(s for s in needs["sections"] if s["key"] == "agent_changes")
    [row] = [r for r in agent["rows"] if r["type"] == "run"]
    review = await _ok(home, "/review", view="all")
    [group] = [g for g in review["groups"] if g["key"].startswith("run:")]
    assert row["link"]["group"] == group["key"]
    assert group["key"].endswith(start.isoformat())


async def test_counts_ask_attention_only_for_needs_you(house: House) -> None:
    home = house.home
    await _capture(home.client, home.auth, home.alice_id, "Gutters?")
    counts = await _ok(home, "/counts")
    assert counts[0]["page"] == "needs_you"
    assert counts[0]["count"] > 0
    assert counts[0]["attention"] is True
    assert all((c["count"], c["attention"]) == (None, False) for c in counts[1:]), (
        counts
    )


async def test_needs_you_sends_no_lead_and_short_words(house: House) -> None:
    home = house.home

    async def seed(uow: UnitOfWorkProtocol) -> None:
        await uow.changes.add_batch([
            make_agent_change(
                actor_kind="import",
                token_name="importer",
                role="importer",
                channel="import",
                record_id=UUID(house.ids["Fix the drip"]),
                field="status",
                new_value="open",
                at=datetime.now(UTC),
            )
        ])
        await uow.commit()

    await execute_use_case(seed)
    needs = await _ok(home, "/needs-you")
    assert "lead" not in needs
    assert needs["imported"].startswith("1 status unchecked since the ")
    assert needs["imported"].endswith(" import")
    columns = {c["key"]: c for c in needs["columns"]}
    assert (columns["why"]["label"], columns["why"]["width"]) == ("Why", 240)
    assert (columns["actions"]["width"], columns["actions"]["min_width"]) == (112, 112)
    assert columns["status"]["drop_rank"] is None
    assert columns["project"]["kind"] == "text"
    searched = await _ok(home, "/needs-you", q="zzz")
    assert searched["empty"] == {"title": "No matches"}


async def test_needs_you_why_says_only_what_other_cells_do_not(house: House) -> None:
    home, today = house.home, household_date()
    asked = str(today - timedelta(days=20))
    roof, summit = house.ids["Roof"], house.ids["Summit Roofing"]
    city = await _party(home, "City building office", "agency")
    await home.create(
        "task",
        "Ask about the permit",
        roof,
        waiting_on_party_id=city,
        asked_on=asked,
    )
    await home.create(
        "task",
        "Chase the quote",
        roof,
        doer_party_id=summit,
        waiting_on_party_id=summit,
        asked_on=asked,
    )
    await home.create("task", "Insulate the attic", roof, status="proposed")
    after = await home.create("task", "Paint the trim", roof)
    added = await home.add_blocker(after, house.ids["Colour"])
    assert added.status_code == 201, added.text
    await _capture(home.client, home.auth, home.alice_id, "Gutters?")
    needs = await _ok(home, "/needs-you")
    rows = {
        r["cells"]["title"]["text"]: r["cells"]
        for s in needs["sections"]
        for r in s["rows"]
    }
    day = rows["Chase the quote"]["why"]["text"]
    assert day.startswith("Asked ")
    assert rows["Ask about the permit"]["why"]["text"] == (
        f"City building office · asked {day.removeprefix('Asked ')}"
    )
    assert "why" not in rows["Book a start date"]
    assert "why" not in rows["Insulate the attic"]
    assert [a["label"] for a in rows["Insulate the attic"]["actions"]["actions"]] == [
        "Yes",
        "No",
    ]
    assert rows["Colour"]["why"]["text"] == "1 task waits"
    assert rows["Gutters?"]["who"]["text"] == "Alice's"
    assert "why" not in rows["Gutters?"]


async def test_record_crumbs_leave_out_phase_and_self(house: House) -> None:
    home = house.home

    async def crumbs(path: str) -> list[str]:
        record = await _ok(home, path)
        assert "context" not in record
        return [c["words"] for c in record["crumbs"]]

    assert await crumbs(f"/tasks/{house.ids['Fix the drip']}") == ["Roof"]
    assert await crumbs(f"/options/{house.ids['White']}") == ["Roof", "Colour"]
    assert await crumbs(f"/projects/{house.ids['Roof']}") == []
    assert await crumbs(f"/phases/{house.ids['Move-in']}") == []
    assert await crumbs(f"/places/{house.ids['Sink']}") == ["Kitchen"]


async def test_record_sends_its_mark(house: House) -> None:
    home = house.home
    task = await _ok(home, f"/tasks/{house.ids['Fix the drip']}")
    assert (task["done"], task["can_complete"], task["avatar"]) == (False, True, None)
    await _patch(home, house.ids[LONG], status="done")
    done = await _ok(home, f"/tasks/{house.ids[LONG]}")
    assert (done["done"], done["can_complete"]) == (True, True), "its mark reopens it"
    party = await _ok(home, f"/parties/{house.ids['Summit Roofing']}")
    assert party["avatar"] == {"initials": "S", "tone": "firm"}
    place = await _ok(home, f"/places/{house.ids['Sink']}")
    assert place["avatar"] == {"initials": "S", "tone": "place"}
    phase = await _ok(home, f"/phases/{house.ids['Move-in']}")
    assert phase["color"] == "chart-0"


async def test_record_has_one_primary_action_per_kind(house: House) -> None:
    home, today = house.home, household_date()
    overdue = await home.create(
        "task",
        "Chase the quote",
        house.ids["Roof"],
        waiting_on_party_id=house.ids["Summit Roofing"],
        asked_on=str(today - timedelta(days=20)),
    )
    proposed = await home.create(
        "task", "Insulate the attic", house.ids["Roof"], status="proposed"
    )

    async def actions(path: str) -> dict[str, dict[str, Any]]:
        found = (await _ok(home, path))["actions"]
        assert sum(a["primary"] for a in found) <= 1, path
        assert not {"move", "merge"} & {a["key"] for a in found}, path
        return {a["key"]: a for a in found}

    def primary(found: dict[str, dict[str, Any]]) -> tuple[str, str]:
        [a] = [a for a in found.values() if a["primary"]]
        return a["key"], a["label"]

    assert primary(await actions(f"/tasks/{overdue}")) == ("chased", "Chased today")
    answer = await actions(f"/tasks/{proposed}")
    assert primary(answer) == ("yes", "Yes")
    assert answer["no"]["label"] == "No"
    assert primary(await actions(f"/decisions/{house.ids['Colour']}")) == (
        "choose",
        "Choose",
    )
    project = await actions(f"/projects/{house.ids['Roof']}")
    assert primary(project) == ("add_step", "Add step")
    assert project["add_decision"]["defaults"] == {
        "parent_id": house.ids["Roof"],
        "type": "decision",
    }
    assert primary(await actions(f"/parties/{house.ids['Summit Roofing']}")) == (
        "change",
        "Change",
    )
    assert primary(await actions(f"/places/{house.ids['Sink']}")) == (
        "change",
        "Change",
    )
    chosen = await home.choose(house.ids["Colour"], house.ids["White"])
    assert chosen.status_code == 200, chosen.text
    settled = await actions(f"/decisions/{house.ids['Colour']}")
    assert settled["reopen_choice"]["label"] == "Reopen"


async def test_record_fields_per_kind_match_spec_11(house: House) -> None:
    home = house.home

    async def fields(path: str) -> dict[str, dict[str, Any]]:
        return {f["key"]: f for f in (await _ok(home, path))["fields"]}

    task = await fields(f"/tasks/{house.ids['Fix the drip']}")
    assert task["places"]["cell"]["link"]["id"] == house.ids["Sink"]
    assert task["project"]["cell"]["link"]["id"] == house.ids["Roof"]
    assert task["waits"]["label"] == "Waits on"
    late = await fields(f"/tasks/{house.ids['Book a start date']}")
    assert late["who"]["label"] == "Who"
    decision = await fields(f"/decisions/{house.ids['Colour']}")
    assert decision["who"]["label"] == "Who"
    assert "pick" not in decision, "the options' inputs say how many to pick"
    assert decision["project"]["cell"]["text"] == "Roof"
    chosen = await home.choose(house.ids["Colour"], house.ids["White"])
    assert chosen.status_code == 200, chosen.text
    record = await _ok(home, f"/decisions/{house.ids['Colour']}")
    settled = {f["key"]: f for f in record["fields"]}
    assert "answer" not in settled, "the chosen option shows it"
    options = {o["title"]: o["status"]["text"] for o in record["options"]}
    assert options["White"] == "Chosen"
    assert settled["pick"]["cell"]["text"] == "One"
    assert settled["decided"]["cell"]["text"].startswith("Alice · ")
    await _patch(home, house.ids[LONG], status="done")
    project = await fields(f"/projects/{house.ids['Roof']}")
    assert project["progress"]["cell"]["text"] == "1/3"
    assert project["next"]["cell"]["link"]["kind"] == "task"
    phase = await fields(f"/phases/{house.ids['Move-in']}")
    assert phase["progress"]["cell"]["text"] == "1/3"
    area = await home.client.patch(
        f"/api/v1/home/places/{house.ids['Kitchen']}",
        json={"why": "plan", "changes": {"area_key": "back_yard"}},
        auth=home.auth,
    )
    assert area.status_code == 200, area.text
    place = await fields(f"/places/{house.ids['Kitchen']}")
    assert place["area"]["cell"]["text"] == "back_yard"


async def test_record_lists_per_kind_match_spec_11(house: House) -> None:
    home, roof = house.home, house.ids["Roof"]
    for n in range(5):
        await home.create("task", f"Step {n}", roof, position=10 + n)
    placed = await home.post(
        f"/items/{house.ids['Fix the drip']}/places", {"place_id": house.ids["Kitchen"]}
    )
    assert placed.status_code == 201, placed.text

    async def lists(path: str) -> dict[str, dict[str, Any]]:
        return {x["key"]: x for x in (await _ok(home, path))["lists"]}

    project = await lists(f"/projects/{roof}")
    steps = project["steps"]
    assert len(steps["entries"]) == 7
    assert steps["more"] == {
        "label": "See all",
        "list": "tasks",
        "query": {"project": roof},
    }
    assert project["parties"]["title"] == "People and firms"
    assert [e["title"] for e in project["parties"]["entries"]] == ["Summit Roofing"]
    assert [e["title"] for e in project["places"]["entries"]] == ["Kitchen", "Sink"]
    task = await lists(f"/tasks/{house.ids['Fix the drip']}")
    assert [e["avatar"]["tone"] for e in task["places"]["entries"]] == [
        "place",
        "place",
    ]
    assert "places" not in await lists(f"/tasks/{house.ids['Book a start date']}")
    party = await lists(f"/parties/{house.ids['Summit Roofing']}")
    assert party[roof]["title"] == "Roof"
    assert [e["title"] for e in party[roof]["entries"]] == [
        "Book a start date",
        "Fix the drip",
    ]
    place = await lists(f"/places/{house.ids['Sink']}")
    assert [e["title"] for e in place[roof]["entries"]] == ["Fix the drip"]


async def test_project_scope_lists_open_steps_then_folded_done(house: House) -> None:
    home, roof = house.home, house.ids["Roof"]
    await _patch(home, house.ids[LONG], status="done")
    read = await _ok(home, "/tasks", project=roof)
    assert (read["view"], read["group"], read["sort"]) == ("steps", "steps", "order")
    assert [(g["key"], g["label"], g["folded"]) for g in read["groups"]] == [
        (roof, "Open", False),
        ("done", "Done", True),
    ]
    assert read["groups"][0]["add_label"] == "Add task"
    assert {
        r["cells"]["title"]["text"]: (r["type"], r["group_key"]) for r in read["rows"]
    } == {
        "Book a start date": ("task", roof),
        "Fix the drip": ("task", roof),
        "Colour": ("decision", roof),
        LONG: ("task", "done"),
    }
    assert {c["key"] for c in read["columns"] if c["grouped"]} == {"project", "phase"}
    by_status = await _ok(home, "/tasks", project=roof, group="status")
    assert by_status["view"] == "steps"


async def test_needs_you_counts_and_folds_a_run_whole(home: HomeApi) -> None:
    project = await home.create("project", "Fence")
    tasks = [await home.create("task", f"Post {n}", project) for n in range(12)]
    start = datetime.now(UTC) - timedelta(days=7, minutes=6)

    async def seed(uow: UnitOfWorkProtocol) -> None:
        await uow.changes.add_batch([
            make_agent_change(
                at=start + timedelta(minutes=2 * n),
                record_id=UUID(task),
                field="lead_time_days",
                new_value="3",
                why="Set the lead times",
                for_person_id=UUID(home.alice_id),
            )
            for n, task in enumerate(tasks)
        ])
        await uow.commit()

    await execute_use_case(seed)
    needs = await _ok(home, "/needs-you")
    agent = next(s for s in needs["sections"] if s["key"] == "agent_changes")
    [run] = agent["rows"]
    assert (run["type"], run["cells"]["why"]["text"]) == ("run", "12 changes")
    assert agent["count"] == 12
    review = await _ok(home, "/review", view="all")
    [group] = [g for g in review["groups"] if g["key"].startswith("run:")]
    assert group["count"] == 12
    # When the run was made; its rows name the agent.
    assert re.fullmatch(r"[A-Z][a-z]{2} \d+, \d+:\d\d\u2013\d+:\d\d", group["meta"])
