"""An agent's new item lands open or Proposed, by type and by how plain its source is."""

from unittest.mock import AsyncMock

import pytest

from src.application.use_cases.work.agent_writes import (
    AgentCreateCommand,
    agent_create_item,
)
from src.domain.entities.work import NOT_RECORDED, ItemType, WorkItem
from src.domain.exceptions import ValidationError
from tests.fixtures.factories import ALICE, make_agent_context, make_work_item
from tests.fixtures.mocks import make_mock_uow

PROJECT = make_work_item(
    type="project", title="Shed", parent_id=None, owner_person_id=ALICE.id
)


def _uow() -> AsyncMock:
    uow = make_mock_uow()
    uow.work_items.get_by_id.return_value = PROJECT
    uow.work_items.next_refs.return_value = [7]
    uow.work_items.save.side_effect = lambda item: item
    return uow


@pytest.mark.parametrize(
    ("item_type", "proposed", "status"),
    [
        ("task", False, "open"),
        ("task", True, "proposed"),
        ("decision", False, "proposed"),
        ("option", True, "proposed"),
    ],
)
async def test_new_item_status(
    item_type: ItemType, proposed: bool, status: str
) -> None:
    uow = _uow()
    if item_type == "option":
        uow.work_items.get_by_id.return_value = make_work_item(
            type="decision", pick="one", status="proposed"
        )
    result = await agent_create_item(
        uow,
        AgentCreateCommand(
            type=item_type,
            title="Paint the shed",
            parent_id=PROJECT.id,
            ctx=make_agent_context(),
            dry_run=False,
            proposed=proposed,
        ),
    )
    assert result.status == status
    saved: WorkItem = uow.work_items.save.call_args.args[0]
    assert saved.status == status
    uow.commit.assert_awaited_once()


async def test_dry_run_reports_proposed_and_writes_nothing() -> None:
    uow = _uow()
    result = await agent_create_item(
        uow,
        AgentCreateCommand(
            type="task",
            title="Paint the shed",
            parent_id=PROJECT.id,
            ctx=make_agent_context(),
            proposed=True,
        ),
    )
    assert (result.item, result.status) == (None, "proposed")
    uow.work_items.save.assert_not_awaited()
    uow.commit.assert_not_awaited()


async def test_dry_run_refuses_a_decider_not_recorded() -> None:
    uow = _uow()
    with pytest.raises(ValidationError, match="Only the import"):
        await agent_create_item(
            uow,
            AgentCreateCommand(
                type="decision",
                title="Which gate",
                parent_id=PROJECT.id,
                ctx=make_agent_context(),
                fields={"decided_by": NOT_RECORDED},
            ),
        )
