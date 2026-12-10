"""Rule 8: every tracker write records one change per changed field, with who and why.

The database's own refusals (an empty why, an agent change with no source) are in
``test_constraints.py``.
"""

from typing import Any

from tests.integration.work._work import WHY, WorkApi


def _fields(changes: list[dict[str, Any]]) -> list[str]:
    return sorted(c["field"] for c in changes)


async def test_update_records_one_change_per_changed_field(work: WorkApi) -> None:
    project = await work.create("project", "Fence", target="2027-05-01")
    task = await work.create("task", "Buy paint", project, notes="Green")
    before = await work.history(task)

    response = await work.client.patch(
        f"/api/v1/work/items/{task}",
        json={
            "why": "Bob found a better colour",
            "changes": {"title": "Buy stain", "notes": "Oak", "lead_time_days": None},
            "expect": {"title": "Buy paint"},
        },
        auth=work.auth,
    )

    assert response.status_code == 200, response.text
    after = await work.history(task)
    new = [c for c in after if c["id"] not in {b["id"] for b in before}]
    assert _fields(new) == ["notes", "title"]
    by_field = {c["field"]: c for c in new}
    assert by_field["title"] == by_field["title"] | {
        "old_value": "Buy paint",
        "new_value": "Buy stain",
        "value_read": "Buy paint",
        "why": "Bob found a better colour",
        "actor_kind": "person",
        "person_id": work.alice_id,
        "channel": "web",
        "state": "applied",
    }
    assert by_field["notes"]["old_value"] == "Green"
    assert by_field["notes"]["new_value"] == "Oak"


async def test_create_records_a_change_per_field_set(work: WorkApi) -> None:
    project = await work.create("project", "Shed", target="2027-03-01")

    history = await work.history(project)
    changes = {c["field"]: c for c in history}

    assert len(changes) == len(history), "a field logged twice"
    assert changes["ref"]["new_value"].startswith("W-")
    assert changes["title"]["new_value"] == "Shed"
    assert changes["target"]["new_value"] == "2027-03-01"
    assert changes["owner_person_id"]["new_value"] == work.alice_id
    assert "parent_id" not in changes
    assert all(c["old_value"] is None and c["why"] == WHY for c in changes.values())


async def test_writes_to_links_dates_places_and_parties_are_logged(
    work: WorkApi,
) -> None:
    project = await work.create("project", "Patio")
    slabs = await work.create("task", "Lay slabs", project)
    base = await work.create("task", "Lay base", project)
    blocker_ref = await work.ref(base)

    link = await work.link(slabs, base)
    assert link.status_code == 201, link.text
    await work.set_date(slabs, "start", "2027-04-01")
    await work.set_date(slabs, "start", "2027-04-08")
    place = (await work.post("/places", {"name": "Back garden"})).json()["id"]
    await work.post(f"/items/{slabs}/places", {"place_id": place})
    ended = await work.post(f"/links/{link.json()}/end", {"blocker_id": base})
    assert ended.status_code == 200, ended.text

    changes = list(reversed(await work.history(slabs)))
    logged = [
        (c["field"], c["old_value"], c["new_value"])
        for c in changes
        if c["field"] not in {"ref", "type", "title", "status", "parent_id", "notes"}
    ]
    assert logged == [
        ("blocked_by", None, blocker_ref),
        ("start", None, "2027-04-01"),
        ("start_source", None, "email"),
        ("start", "2027-04-01", "2027-04-08"),
        ("place", None, "Back garden"),
        ("blocked_by", blocker_ref, None),
    ]


async def test_party_update_logs_only_changed_fields(work: WorkApi) -> None:
    party = (
        await work.post("/parties", {"name": "Bob's Tiles", "kind": "firm"})
    ).json()["id"]
    before = await work.history(party)

    response = await work.client.patch(
        f"/api/v1/work/parties/{party}",
        json={
            "why": "Renamed",
            "changes": {"name": "Bob's Tiling", "trade": "tiler", "kind": "firm"},
        },
        auth=work.auth,
    )

    assert response.status_code == 200, response.text
    new = (await work.history(party))[: -len(before)]
    assert _fields(new) == ["name", "trade"]


async def test_unchanged_write_records_nothing(work: WorkApi) -> None:
    project = await work.create("project", "Gate")
    before = await work.history(project)

    response = await work.client.patch(
        f"/api/v1/work/items/{project}",
        json={"why": WHY, "changes": {"title": "Gate"}},
        auth=work.auth,
    )

    assert response.status_code == 200, response.text
    assert await work.history(project) == before
