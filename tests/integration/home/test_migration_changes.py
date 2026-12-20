"""A change a migration made (actor ``system``, channel ``migration``) reads on History as
by the app, offers no Undo on any list, and an undo of it is refused."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from src.application.runner import execute_use_case
from src.domain.entities.home import Change
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from tests.integration.home.test_agent_face import mcp_app
from tests.integration.home.test_agent_phases import _world

WHY = "The field for what a missed firm due costs is gone: its words are in the notes"


async def _migrated(uow: UnitOfWorkProtocol, item_id: UUID) -> Change:
    change = Change(
        id=uuid4(),
        at=datetime.now(UTC),
        actor_kind="system",
        person_id=None,
        for_person_id=None,
        token_name=None,
        role=None,
        channel="migration",
        record_kind="item",
        record_id=item_id,
        field="notes",
        value_read=None,
        old_value="",
        new_value="If the firm due is missed: a late fee",
        why=WHY,
        source=None,
        state="applied",
    )
    await uow.changes.add_batch([change])
    await uow.commit()
    return change


async def test_a_migrations_change_reads_as_the_apps_and_offers_no_undo() -> None:
    async with mcp_app() as client:
        w = await _world(client)
        item = w.ids["Set posts"]
        change = await execute_use_case(_migrated, UUID(item))

        history = await client.get(f"/api/v1/home/records/{item}/history", auth=w.auth)
        assert history.status_code == 200, history.text
        newest = history.json()["entries"][0]
        assert (newest["headline"], newest["by"], newest["why"]) == (
            "Notes added",
            "The app",
            WHY,
        )
        assert newest["changes"][0]["channel"] == "migration"

        review = await w.review()
        assert str(change.id) not in str(review)
        undo = await client.post(f"/api/v1/home/changes/{change.id}/undo", auth=w.auth)
        assert undo.status_code == 422, undo.text
        assert (
            "Only an agent's applied change, or your own to an item, can be undone"
            in undo.text
        )
