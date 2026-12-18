"""Parties, places, and the items they link to."""

import pytest

from tests.integration.work._work import WHY, WorkApi, error_code


async def test_party_appears_once_however_many_items_name_it(work: WorkApi) -> None:
    response = await work.post("/parties", {"name": "Bob's Fencing", "kind": "firm"})
    assert response.status_code == 201, response.text
    party = response.json()["id"]
    project = await work.create("project", "Fence")
    posts = await work.create("task", "Set posts", project, doer_party_id=party)
    rails = await work.create("task", "Hang rails", project, doer_party_id=party)
    quote = await work.create(
        "task",
        "Get a quote",
        project,
        waiting_on_party_id=party,
        asked_on="2026-12-01",
    )

    read = await work.tracker()

    assert [p["id"] for p in read["parties"]] == [party]
    items = {i["id"]: i for i in read["items"]}
    assert items[posts]["doer_party_id"] == items[rails]["doer_party_id"] == party
    assert items[quote]["waiting_on_party_id"] == party


async def test_place_area_is_readable_on_its_items(work: WorkApi) -> None:
    house = await work.post("/places", {"name": "House"})
    kitchen = await work.post(
        "/places",
        {
            "name": "Kitchen",
            "fields": {"area_key": "kitchen", "part_of_id": house.json()["id"]},
        },
    )
    assert kitchen.status_code == 201, kitchen.text
    place = kitchen.json()
    project = await work.create("project", "Kitchen refresh")
    tiles = await work.create("task", "Tile the splashback", project)
    added = await work.post(f"/items/{tiles}/places", {"place_id": place["id"]})
    assert added.status_code == 201, added.text

    read = await work.tracker()

    item = next(i for i in read["items"] if i["id"] == tiles)
    places = {p["id"]: p for p in read["places"]}
    assert item["place_ids"] == [place["id"]]
    assert places[item["place_ids"][0]]["area_key"] == "kitchen"
    assert places[place["id"]]["part_of_id"] == house.json()["id"]


async def test_ending_an_items_place_keeps_the_place(work: WorkApi) -> None:
    place = (await work.post("/places", {"name": "Shed"})).json()["id"]
    project = await work.create("project", "Shed roof")
    task = await work.create("task", "Felt the roof", project)
    await work.post(f"/items/{task}/places", {"place_id": place})

    ended = await work.post(f"/items/{task}/places/end", {"place_id": place})

    assert ended.status_code == 200, ended.text
    read = await work.tracker()
    assert next(i for i in read["items"] if i["id"] == task)["place_ids"] == []
    assert [p["id"] for p in read["places"]] == [place]


@pytest.mark.parametrize(
    ("path", "body", "twice"),
    [
        (
            "/items",
            {"type": "project", "title": "Roof", "fields": {"title": "Roof"}},
            "title",
        ),
        (
            "/items",
            {"type": "project", "title": "Roof", "fields": {"status": "done"}},
            "status",
        ),
        (
            "/parties",
            {"name": "A roofer", "kind": "firm", "fields": {"name": "B"}},
            "name",
        ),
        (
            "/parties",
            {"name": "A roofer", "kind": "firm", "fields": {"kind": "person"}},
            "kind",
        ),
        ("/places", {"name": "Kitchen", "fields": {"name": "Hall"}}, "name"),
    ],
)
async def test_a_field_sent_twice_gets_422(
    work: WorkApi, path: str, body: dict, twice: str
) -> None:
    response = await work.post(path, body)

    assert response.status_code == 422, response.text
    assert error_code(response) == "VALIDATION_ERROR"
    assert f"Give {twice} once" in response.json()["error"]["message"]
    assert await work.items() == {}


async def test_a_party_cannot_be_a_member_of_itself(work: WorkApi) -> None:
    groups = []
    for name in ("Crew", "Team"):
        response = await work.post("/parties", {"name": name, "kind": "group"})
        assert response.status_code == 201, response.text
        groups.append(response.json()["id"])
    crew, team = groups
    joined = await work.client.patch(
        f"/api/v1/work/parties/{crew}",
        json={"changes": {"member_of_id": team}, "why": WHY},
        auth=work.auth,
    )
    assert joined.status_code == 200, joined.text
    loop = await work.client.patch(
        f"/api/v1/work/parties/{team}",
        json={"changes": {"member_of_id": crew}, "why": WHY},
        auth=work.auth,
    )
    assert loop.status_code == 422, loop.text
