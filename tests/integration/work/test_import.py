"""The import through the ext API, its importer role, and the cutover checks."""

from typing import Any

import pytest

from src.domain.service_tokens import RoleSpec
from src.interface.api.app import create_app
from tests.integration.api._tokens import (
    create_token,
    effective_routes,
    test_role,  # ruff: ignore[unused-import] (fixture)
)
from tests.integration.work._work import (
    WorkApi,
    error_code,
    importer_token,
    read_checks,
    send_import,
)

IMPORT = "/api/ext/v1/tracker/import"
CHECKS = "/api/ext/v1/tracker/checks"


def _batch(alice_id: str) -> dict[str, Any]:
    """A clean batch: two projects, tasks, a decision with options, links, history."""
    return {
        "parties": [
            {"key": "P1", "name": "Bob's Fencing", "kind": "firm"},
            {"key": "P2", "name": "Fence Co office", "kind": "group"},
        ],
        "places": [
            {"key": "L1", "name": "Garden", "area_key": "garden"},
            {"key": "L2", "name": "Back fence", "part_of": "L1"},
        ],
        "items": [
            {
                "key": "J1",
                "type": "project",
                "title": "Fence",
                "status": "Open",
                "owner_person_id": alice_id,
                "former_ids": ["OLD-1"],
            },
            {
                "key": "T1",
                "type": "task",
                "title": "Set posts",
                "status": "open",
                "parent": "J1",
                "doer": "P1",
                "places": ["L2"],
                "former_ids": ["OLD-2", "OLD-2b"],
            },
            {
                "key": "T2",
                "type": "task",
                "title": "Hang rails",
                "status": "done",
                "parent": "J1",
            },
            {
                "key": "D1",
                "type": "decision",
                "title": "Which wood",
                "status": "On hold",
                "parent": "J1",
                "owner_person_id": alice_id,
            },
            {
                "key": "O1",
                "type": "option",
                "title": "Oak",
                "status": "open",
                "parent": "D1",
            },
            {
                "key": "J2",
                "type": "project",
                "title": "Shed",
                "status": "proposed",
            },
        ],
        "links": [
            {"item": "T1", "blocker": "D1"},
            {"item": "J2", "blocker": "J1"},
        ],
        "changes": [
            {
                "item": "T2",
                "at": "2026-10-03",
                "field": "status",
                "old_value": "open",
                "new_value": "done",
                "why": "Finished",
                "source": "old record",
            }
        ],
    }


async def test_same_batch_twice_adds_nothing_the_second_time(work: WorkApi) -> None:
    bearer = await importer_token(work)
    batch = _batch(work.alice_id)

    first = await send_import(work.client, bearer, batch)
    assert first.status_code == 200, first.text
    checks_after_first = await read_checks(work.client, bearer)
    second = await send_import(work.client, bearer, batch)

    assert second.status_code == 200, second.text
    assert first.json()["added"] == {
        "items": 6,
        "links": 2,
        "parties": 2,
        "places": 2,
        "changes": 1,
    }
    assert second.json()["added"] == dict.fromkeys(first.json()["added"], 0)
    assert second.json()["unchanged"] == first.json()["added"]
    assert second.json()["refs"] == first.json()["refs"]
    assert await read_checks(work.client, bearer) == checks_after_first


async def test_later_batch_names_records_an_earlier_batch_added(
    work: WorkApi,
) -> None:
    """The cutover sends several batches: a later one names an earlier one's party,
    place, and items by key."""
    bearer = await importer_token(work)
    assert (await send_import(work.client, bearer, _batch(work.alice_id))).is_success

    response = await send_import(
        work.client,
        bearer,
        {
            "parties": [
                {
                    "key": "P9",
                    "name": "Fence Co yard",
                    "kind": "group",
                    "member_of": "P2",
                }
            ],
            "places": [{"key": "L9", "name": "Gate", "part_of": "L1"}],
            "items": [
                {
                    "key": "T9",
                    "type": "task",
                    "title": "Paint the fence",
                    "status": "open",
                    "parent": "J1",
                    "doer": "P1",
                    "places": ["L2", "L9"],
                },
                {
                    "key": "O9",
                    "type": "option",
                    "title": "Pine",
                    "status": "open",
                    "parent": "D1",
                },
            ],
            "links": [{"item": "T9", "blocker": "T1"}],
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["added"] == {
        "items": 2,
        "links": 1,
        "parties": 1,
        "places": 1,
        "changes": 0,
    }
    read = await work.tracker()
    by_title = {i["title"]: i for i in read["items"]}
    places = {p["id"]: p["name"] for p in read["places"]}
    parties = {p["id"]: p["name"] for p in read["parties"]}
    painted = by_title["Paint the fence"]
    assert painted["parent_id"] == by_title["Fence"]["id"]
    assert parties[painted["doer_party_id"]] == "Bob's Fencing"
    assert sorted(places[p] for p in painted["place_ids"]) == ["Back fence", "Gate"]
    assert painted["blocker_ids"] == [by_title["Set posts"]["id"]]
    assert by_title["Pine"]["parent_id"] == by_title["Which wood"]["id"]
    history = await work.history(painted["id"])
    assert {c["new_value"] for c in history if c["field"] == "place"} == {
        "Back fence",
        "Gate",
    }


async def test_batch_naming_a_key_held_nowhere_is_refused_whole(
    work: WorkApi,
) -> None:
    bearer = await importer_token(work)
    assert (await send_import(work.client, bearer, _batch(work.alice_id))).is_success
    before = await read_checks(work.client, bearer)

    response = await send_import(
        work.client,
        bearer,
        {
            "items": [
                {
                    "key": "T9",
                    "type": "task",
                    "title": "Paint the fence",
                    "status": "open",
                    "parent": "J1",
                    "places": ["L404"],
                }
            ]
        },
    )

    assert response.status_code == 422, response.text
    assert error_code(response) == "VALIDATION_ERROR"
    assert "L404" in response.json()["error"]["message"]
    assert await read_checks(work.client, bearer) == before


async def test_fallback_that_is_not_an_option_is_refused(work: WorkApi) -> None:
    bearer = await importer_token(work)
    batch = _batch(work.alice_id)
    batch["items"].append({
        "key": "T7",
        "type": "task",
        "title": "Ask the yard",
        "status": "open",
        "parent": "D1",
    })
    decision = next(i for i in batch["items"] if i["key"] == "D1")
    decision["fallback"] = "T7"

    response = await send_import(work.client, bearer, batch)

    assert response.status_code == 422, response.text
    assert "Item D1" in response.json()["error"]["message"]
    assert (await read_checks(work.client, bearer))["counts"] == {}


async def test_new_item_with_a_used_former_id_is_refused(work: WorkApi) -> None:
    bearer = await importer_token(work)
    assert (await send_import(work.client, bearer, _batch(work.alice_id))).is_success
    before = await read_checks(work.client, bearer)

    response = await send_import(
        work.client,
        bearer,
        {
            "parties": [{"key": "P9", "name": "Alice's Joiner", "kind": "person"}],
            "items": [
                {
                    "key": "T9",
                    "type": "task",
                    "title": "Paint the fence",
                    "status": "open",
                    "parent": "J1",
                    "former_ids": ["OLD-2"],
                }
            ],
        },
    )

    assert response.status_code == 422, response.text
    assert "OLD-2" in response.json()["error"]["message"]
    assert await read_checks(work.client, bearer) == before
    parties = (await work.tracker())["parties"]
    assert "Alice's Joiner" not in {p["name"] for p in parties}


async def test_batch_that_would_close_a_loop_is_refused_whole(work: WorkApi) -> None:
    bearer = await importer_token(work)
    batch = _batch(work.alice_id)
    batch["links"].append({"item": "J1", "blocker": "J2"})

    response = await send_import(work.client, bearer, batch)

    assert response.status_code == 422, response.text
    assert error_code(response) == "LOOP"
    checks = await read_checks(work.client, bearer)
    assert (checks["counts"], checks["links"], checks["former_ids"]) == ({}, [], {})
    read = await work.tracker()
    assert (read["items"], read["parties"], read["places"]) == ([], [], [])


async def test_batch_closing_a_loop_with_held_records_is_refused_whole(
    work: WorkApi,
) -> None:
    """The importer sends its whole set each time; this time with one task more,
    whose link closes a loop through the records already held."""
    bearer = await importer_token(work)
    batch = _batch(work.alice_id)
    assert (await send_import(work.client, bearer, batch)).is_success
    before = await read_checks(work.client, bearer)
    batch["items"].append({
        "key": "T5",
        "type": "task",
        "title": "Clear the shed base",
        "status": "open",
        "parent": "J2",
    })
    batch["links"].append({"item": "T1", "blocker": "T5"})

    response = await send_import(work.client, bearer, batch)

    assert response.status_code == 422, response.text
    assert error_code(response) == "LOOP"
    assert await read_checks(work.client, bearer) == before


async def test_imported_history_keeps_its_date_and_is_the_imports(
    work: WorkApi,
) -> None:
    bearer = await importer_token(work)
    assert (await send_import(work.client, bearer, _batch(work.alice_id))).is_success
    hung = next(i for i in (await work.items()).values() if i["title"] == "Hang rails")

    history = await work.history(hung["id"])

    old = next(c for c in history if c["why"] == "Finished")
    assert old["at"].startswith("2026-10-03")
    assert (old["actor_kind"], old["channel"], old["token_name"]) == (
        "import",
        "import",
        "importer",
    )
    assert old["source"] == "old record"
    assert {c["channel"] for c in history} == {"import"}


async def test_imported_change_times_are_kept_in_utc_and_in_time_order(
    work: WorkApi,
) -> None:
    """A time with an offset is stored in UTC: 23:00 at UTC-8 on Nov 30 is 07:00 on
    Dec 1, so it comes after 02:00 UTC on Dec 1, not before."""
    bearer = await importer_token(work)
    assert (await send_import(work.client, bearer, _batch(work.alice_id))).is_success
    hung = next(i for i in (await work.items()).values() if i["title"] == "Hang rails")
    response = await send_import(
        work.client,
        bearer,
        {"changes": [
            {"item": "T2", "at": at, "field": "title", "old_value": old,
             "new_value": new, "why": "Renamed"}
            for at, old, new in (
                ("2026-12-01T02:00:00+00:00", "a", "b"),
                ("2026-11-30T23:00:00-08:00", "b", "c"),
            )
        ]},
    )  # fmt: skip
    assert response.status_code == 200, response.text

    renamed = [c for c in await work.history(hung["id"]) if c["why"] == "Renamed"]

    assert [(c["new_value"], c["at"]) for c in renamed] == [
        ("c", "2026-12-01T07:00:00Z"),
        ("b", "2026-12-01T02:00:00Z"),
    ]


async def test_cutover_checks_match_a_clean_import(work: WorkApi) -> None:
    bearer = await importer_token(work)
    imported = await send_import(work.client, bearer, _batch(work.alice_id))
    refs = imported.json()["refs"]

    checks = await read_checks(work.client, bearer)

    assert checks["counts"] == {
        "project": {"open": 1, "proposed": 1},
        "task": {"open": 1, "done": 1},
        "decision": {"on_hold": 1},
        "option": {"open": 1},
    }
    assert checks["links"] == sorted(
        [
            {"item": refs["T1"], "blocker": refs["D1"]},
            {"item": refs["J2"], "blocker": refs["J1"]},
        ],
        key=lambda link: (link["item"], link["blocker"]),  # ruff: ignore[reimplemented-operator]
    )
    assert checks["loops"] == []
    assert checks["unplaced"] == []
    assert checks["unowned"] == []
    assert checks["passed"] is True
    assert checks["former_ids"] == {
        "OLD-1": refs["J1"],
        "OLD-2": refs["T1"],
        "OLD-2b": refs["T1"],
    }


async def test_cutover_checks_list_open_work_under_a_proposed_project(
    work: WorkApi,
) -> None:
    bearer = await importer_token(work)
    batch = _batch(work.alice_id)
    batch["items"].append({
        "key": "T7",
        "type": "task",
        "title": "Level the shed base",
        "status": "open",
        "parent": "J2",
    })
    imported = await send_import(work.client, bearer, batch)
    assert imported.status_code == 200, imported.text

    checks = await read_checks(work.client, bearer)

    assert checks["unowned"] == [imported.json()["refs"]["T7"]]
    assert checks["unplaced"] == []
    assert checks["passed"] is False


async def test_importer_token_imports_and_reads_checks_only(work: WorkApi) -> None:
    session = work.auth
    bearer = await importer_token(work)

    assert (await send_import(work.client, bearer, {"items": []})).status_code == 200
    assert (await work.client.get(CHECKS, auth=bearer)).status_code == 200
    own = await work.client.get("/api/ext/v1/token", auth=bearer)
    assert (own.status_code, own.json()["role"]) == (200, "importer")
    for method, path in (
        ("GET", "/api/v1/work/tracker"),
        ("POST", "/api/v1/work/items"),
        ("GET", "/api/v1/persons/"),
        ("GET", "/api/v1/tokens"),
    ):
        response = await work.client.request(method, path, json={}, auth=bearer)
        assert response.status_code == 401, (path, response.text)
    # The session still works; only the bearer is refused.
    assert (
        await work.client.get("/api/v1/work/tracker", auth=session)
    ).status_code == 200


def test_ext_routes_are_the_token_import_and_checks() -> None:
    """Every ext route is tested here for the importer; a new one must be added."""
    ext = {
        (path, method)
        for path, methods, _ in effective_routes(create_app())
        if path.startswith("/api/ext/")
        for method in methods
    }
    assert ext == {
        ("/api/ext/v1/token", "GET"),
        (IMPORT, "POST"),
        (CHECKS, "GET"),
        # tracker:read and tracker:export, which the importer holds, reach the copy's
        # routes, so a rehearsal can pull a copy.
        ("/api/ext/v1/tracker/version", "GET"),
        ("/api/ext/v1/tracker/export", "GET"),
        # finance:read only; the importer's 403 is tested in test_read_api.py.
        ("/api/ext/v1/meta", "GET"),
        ("/api/ext/v1/transactions", "GET"),
        ("/api/ext/v1/settlements", "GET"),
        ("/api/ext/v1/balances", "GET"),
        # The plan model's push, on its own role (test_money.py).
        ("/api/ext/v1/money/snapshots", "PUT"),
        # The daily notice and its replies, on the sync role (test_notices.py).
        ("/api/ext/v1/tracker/notices", "GET"),
        ("/api/ext/v1/tracker/items/{ref}/done", "POST"),
        ("/api/ext/v1/tracker/items/{ref}/undone", "POST"),
        ("/api/ext/v1/tracker/captures", "POST"),
        ("/api/ext/v1/tracker/open-items", "GET"),
    }


async def test_other_roles_get_403_on_the_import_and_checks(
    work: WorkApi,
    test_role: RoleSpec,  # ruff: ignore[redefined-while-unused]
) -> None:
    _, bearer = await create_token(work.client, work.auth, name="job", role="test")
    work.client.cookies.clear()

    imported = await send_import(work.client, bearer, _batch(work.alice_id))
    checks = await work.client.get(CHECKS, auth=bearer)

    assert imported.status_code == 403, imported.text
    assert checks.status_code == 403, checks.text
    assert (await work.items()) == {}


async def test_a_record_that_fails_the_schema_gets_the_ext_error(
    work: WorkApi,
) -> None:
    bearer = await importer_token(work)

    response = await send_import(
        work.client,
        bearer,
        {"items": [{"key": "T9", "type": "task", "status": "open"}]},
    )

    assert response.status_code == 422, response.text
    assert response.json() == {
        "error": {
            "code": "VALIDATION_ERROR",
            "message": "items.0.title: Field required",
        }
    }


def _settled_decision(status: str, alice_id: str) -> dict[str, Any]:
    return {
        "owner_person_id": alice_id,
        "key": "D9",
        "type": "decision",
        "title": "Which gate",
        "status": status,
        "parent": "J1",
        "decided_by": "not_recorded",
        "outcome": "A wooden gate",
    }


async def test_only_the_import_records_a_decider_as_not_recorded(
    work: WorkApi,
) -> None:
    bearer = await importer_token(work)
    batch = _batch(work.alice_id)
    refused = await send_import(
        work.client,
        bearer,
        {**batch, "items": [*batch["items"], _settled_decision("open", work.alice_id)]},
    )
    assert refused.status_code == 422
    assert "decider not recorded" in refused.json()["error"]["message"]
    imported = await send_import(
        work.client,
        bearer,
        {
            **batch,
            "items": [*batch["items"], _settled_decision("final", work.alice_id)],
        },
    )
    assert imported.status_code == 200, imported.text
    work.client.cookies.clear()
    tracker = (await work.client.get("/api/v1/work/tracker", auth=work.auth)).json()
    [decision] = [i for i in tracker["items"] if i["title"] == "Which gate"]
    assert (decision["status"], decision["decided_by"]) == ("final", "not_recorded")
    view = (await work.client.get("/api/v1/work", auth=work.auth)).json()
    decisions = [*view["to_decide"], *view["ours_to_decide"]]
    assert "Which gate" not in {x["title"] for x in decisions}
    project = next(i["id"] for i in tracker["items"] if i["title"] == "Fence")
    created = await work.post(
        "/items",
        {
            "type": "decision",
            "title": "Which latch",
            "parent_id": project,
            "fields": {"owner_person_id": work.alice_id, "decided_by": "not_recorded"},
        },
    )
    assert created.status_code == 422
    assert "Only the import" in created.json()["error"]["message"]


def _task(key: str, parent: str, **fields: Any) -> dict[str, Any]:
    return {"key": key, "type": "task", "title": f"Task {key}", "status": "open",
            "parent": parent, **fields}  # fmt: skip


@pytest.mark.parametrize(
    ("batch", "words"),
    [
        (
            {"items": [_task("M1", "J1", status="merged", merged_into="M2"),
                       _task("M2", "J1"), _task("C1", "M1")]},
            "merged",
        ),
        ({"items": [_task("M3", "J1", status="merged", merged_into="M3")]}, "merged"),
        (
            {"places": [{"key": "A", "name": "A", "part_of": "B"},
                        {"key": "B", "name": "B", "part_of": "A"}]},
            "inside itself",
        ),
        (
            {"parties": [{"key": "X", "name": "X", "kind": "group", "member_of": "Y"},
                         {"key": "Y", "name": "Y", "kind": "group", "member_of": "X"}]},
            "inside itself",
        ),
        ({"items": [_task("F1", "J1", former_ids=["W-1"])]}, "reads as a ref"),
        (
            {"items": [_task("D1", "J1", dates=[
                {"kind": "start", "value": "2027-01-01"},
                {"kind": "start", "value": "2027-02-01"}])]},
            "given twice",
        ),
        (
            {"changes": [{"item": "J1", "at": "2026-11-01", "field": "title",
                          "old_value": "a", "new_value": "b", "why": " "}]},
            "why",
        ),
    ],
)  # fmt: skip
async def test_the_import_refuses_what_a_single_write_refuses(
    work: WorkApi, batch: dict[str, Any], words: str
) -> None:
    bearer = await importer_token(work)
    assert (await send_import(work.client, bearer, _batch(work.alice_id))).is_success
    before = await read_checks(work.client, bearer)

    response = await send_import(work.client, bearer, batch)

    assert response.status_code == 422, response.text
    assert error_code(response) == "VALIDATION_ERROR"
    assert words in response.json()["error"]["message"]
    assert await read_checks(work.client, bearer) == before
