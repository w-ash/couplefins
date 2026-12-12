"""Priority lists, parties, places, and the items they link to."""

import pytest

from tests.integration.work._work import (
    WHY,
    WorkApi,
    error_code,
    importer_token,
    send_import,
)


async def test_newest_priority_list_comes_first_and_older_stays_readable(
    work: WorkApi,
) -> None:
    fence = await work.create("project", "Paint the fence")
    first = await work.post("/priority-lists", {"steps": [{"text": "Shed first"}]})
    assert first.status_code == 201, first.text
    second = await work.post(
        "/priority-lists",
        {
            "steps": [
                {"text": "Fence first", "item_ids": [fence]},
                {"text": "Then shed"},
            ]
        },
    )
    assert second.status_code == 201, second.text

    lists = await work.get("/priority-lists")

    assert [lst["id"] for lst in lists] == [second.json()["id"], first.json()["id"]]
    assert [s["text"] for s in lists[0]["steps"]] == ["Fence first", "Then shed"]
    assert lists[1]["steps"] == [{"position": 1, "text": "Shed first", "item_ids": []}]
    assert lists[0]["writer_person_id"] == work.alice_id


async def test_priority_list_with_no_steps_gets_422(work: WorkApi) -> None:
    response = await work.post("/priority-lists", {"steps": []})
    assert response.status_code == 422
    assert await work.get("/priority-lists") == []


async def test_priority_step_with_blank_words_gets_422(work: WorkApi) -> None:
    response = await work.post("/priority-lists", {"steps": [{"text": "   "}]})
    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_ERROR"


async def test_step_links_items_without_changing_the_writers_words(
    work: WorkApi,
) -> None:
    project = await work.create("project", "Garden")
    beds = await work.create("task", "Dig the beds", project)
    seeds = await work.create("task", "Order seeds", project)
    words = "Beds before seeds — the frost date is close, don't wait on Bob's list!"

    response = await work.post(
        "/priority-lists", {"steps": [{"text": words, "item_ids": [beds, seeds]}]}
    )

    assert response.status_code == 201, response.text
    (step,) = (await work.get("/priority-lists"))[0]["steps"]
    assert step["text"] == words
    assert set(step["item_ids"]) == {beds, seeds}


async def test_priority_step_naming_an_unknown_item_gets_404(work: WorkApi) -> None:
    response = await work.post(
        "/priority-lists",
        {
            "steps": [
                {"text": "Fence", "item_ids": ["00000000-0000-0000-0000-000000000001"]}
            ]
        },
    )
    assert response.status_code == 404
    assert await work.get("/priority-lists") == []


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


async def test_imported_party_named_by_many_items_is_one_record(work: WorkApi) -> None:
    bearer = await importer_token(work)
    response = await send_import(
        work.client,
        bearer,
        {
            "parties": [{"key": "P1", "name": "Alice's Plumber", "kind": "person"}],
            "items": [
                {
                    "key": "J1",
                    "type": "project",
                    "title": "Bathroom",
                    "status": "open",
                    "owner_person_id": work.alice_id,
                },
                *(
                    {
                        "key": f"T{n}",
                        "type": "task",
                        "title": f"Fit part {n}",
                        "status": "open",
                        "parent": "J1",
                        "doer": "P1",
                    }
                    for n in range(3)
                ),
            ],
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["added"]["parties"] == 1

    read = await work.tracker()

    assert len(read["parties"]) == 1
    party = read["parties"][0]["id"]
    tasks = [i for i in read["items"] if i["type"] == "task"]
    assert [t["doer_party_id"] for t in tasks] == [party] * 3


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
