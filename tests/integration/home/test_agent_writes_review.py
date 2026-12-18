"""v1.19.0: a party linked to a person another party holds, and the owner an agent's
yes sets, each found by review before its fix."""

from tests.integration.home.test_agent_face import call, mcp_app
from tests.integration.home.test_agent_records import SAID, _read_all, _setup


async def test_person_id_another_party_holds_is_refused_cleanly() -> None:
    async with mcp_app() as client:
        auth, writer, _ = await _setup(client)
        alice = next(
            i["owner_person_id"]
            for i in (await _read_all(client, auth))["items"]
            if i["title"] == "Shed"
        )
        first = await call(
            client, writer, "set_party", name="Dana", kind="person",
            person_id=alice, **SAID,
        )  # fmt: skip
        assert "error" not in first, first
        dry = await call(
            client, writer, "set_party", name="Alice mobile", kind="person",
            person_id=alice, why="w", source="s",
        )  # fmt: skip
        second = await call(
            client, writer, "set_party", name="Alice mobile", kind="person",
            person_id=alice, **SAID,
        )  # fmt: skip
        assert (dry.get("code"), second.get("code")) == (
            "VALIDATION_ERROR",
            "VALIDATION_ERROR",
        ), (dry, second)


async def test_opening_an_unowned_proposed_project_reports_the_owner_it_sets() -> None:
    async with mcp_app() as client:
        auth, writer, _ = await _setup(client)
        shed = next(
            i for i in (await _read_all(client, auth))["items"] if i["title"] == "Shed"
        )
        made = await client.post(
            "/api/v1/home/items",
            json={"type": "project", "title": "Deck", "why": "idea",
                  "status": "proposed"},
            auth=auth,
        )  # fmt: skip
        assert made.status_code == 201, made.text
        deck = next(
            i for i in (await _read_all(client, auth))["items"] if i["title"] == "Deck"
        )
        assert deck["owner_person_id"] is None, deck
        found = await call(
            client, writer, "search_items", query="Deck", open_only=False
        )
        ref = found["items"][0]["ref"]
        out = await call(
            client, writer, "update_item", item=ref,
            changes={"status": "open"}, **SAID,
        )  # fmt: skip
        after = next(
            i for i in (await _read_all(client, auth))["items"] if i["title"] == "Deck"
        )
        assert after["owner_person_id"] == shed["owner_person_id"]
        assert "owner_person_id" in {f["field"] for f in out["fields"]}, out
