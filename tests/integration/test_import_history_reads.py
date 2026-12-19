"""v1.19.1: the data the import left (its change history, a decider not recorded,
former IDs) still reads after the import is gone."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from attrs import evolve
from httpx import AsyncClient

from src.application.runner import execute_use_case
from src.domain.entities.home import Change
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from tests.integration.conftest import Couple
from tests.integration.home._home import WHY, HomeApi, first_view_of, sync_token


async def test_the_data_the_import_left_still_reads(
    client: AsyncClient, couple: Couple
) -> None:
    home = HomeApi(client, couple)
    project = await home.create("project", "Gate")
    decision = await home.create("decision", "Which latch", project)
    task = await home.create("task", "Hang gate", project)

    async def seed(uow: UnitOfWorkProtocol) -> None:
        item = await uow.items.get_by_id(UUID(decision))
        assert item is not None
        await uow.items.save(
            evolve(item, status="final", decided_by="not_recorded", outcome="Iron")
        )
        await uow.item_former_ids.add_batch([("OLD-7", UUID(task))])
        await uow.changes.add_batch([
            Change(
                id=uuid4(), at=datetime.now(UTC), actor_kind="import",
                person_id=None, for_person_id=None, token_name="importer",
                role="importer", channel="import", record_kind="item",
                record_id=UUID(task), field="status", value_read=None,
                old_value=None, new_value="open", why="Imported", source="old",
                state="applied",
            )
        ])  # fmt: skip
        await uow.commit()

    await execute_use_case(seed)

    history = await home.history(task)
    assert any(h["actor_kind"] == "import" for h in history)
    view = await first_view_of(home.alice_id)
    assert "from the import" in (view.imported or "")
    whole = await home.get_all()
    [d] = [i for i in whole["items"] if i["id"] == decision]
    assert d["decided_by"] == "not_recorded"
    edited = await home.client.patch(
        f"/api/v1/home/items/{decision}",
        json={"why": WHY, "changes": {"notes": "Kept"}},
        auth=home.auth,
    )
    assert edited.status_code == 200, edited.text
    bearer = await sync_token(home)
    home.client.cookies.clear()
    export = await home.client.get("/api/ext/v1/home/export", auth=bearer)
    assert export.status_code == 200, export.text
    body = export.json()
    [t] = [i for i in body["items"] if i["title"] == "Hang gate"]
    assert t["former_ids"] == ["OLD-7"]
    version = await home.client.get("/api/ext/v1/home/version", auth=bearer)
    assert version.status_code == 200, version.text
    assert set(version.json()) == {"version"} or "version" in version.json()
