"""An agent's new item lands open at once, a project or decision with an owner."""

from unittest.mock import AsyncMock
from uuid import UUID

import pytest

from src.application.use_cases.work.agent_writes import (
    AgentCreateCommand,
    agent_create_item,
)
from src.domain.entities.work import NOT_RECORDED, ItemType, WorkItem
from src.domain.exceptions import ValidationError
from tests.fixtures.factories import ALICE, BOB, make_agent_context, make_work_item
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


@pytest.mark.parametrize("item_type", ["task", "project", "decision", "option"])
async def test_a_new_item_lands_open(item_type: ItemType) -> None:
    uow = _uow()
    if item_type == "option":
        uow.work_items.get_by_id.return_value = make_work_item(
            type="decision", pick="one", status="open", owner_person_id=ALICE.id
        )
    result = await agent_create_item(
        uow,
        AgentCreateCommand(
            type=item_type,
            title="Paint the shed",
            parent_id=None if item_type == "project" else PROJECT.id,
            ctx=make_agent_context(),
        ),
    )
    assert result.status == "open"
    saved: WorkItem = uow.work_items.save.call_args.args[0]
    assert saved.status == "open"
    uow.commit.assert_awaited_once()


@pytest.mark.parametrize(
    ("item_type", "given", "owner"),
    [
        ("project", None, ALICE.id),
        ("decision", None, ALICE.id),
        ("decision", BOB.id, BOB.id),
        ("task", None, None),
    ],
)
async def test_a_new_project_or_decision_is_owned(
    item_type: ItemType, given: UUID | None, owner: UUID | None
) -> None:
    """Owned by the owner given, else by the person the token acts for (Alice)."""
    uow = _uow()
    result = await agent_create_item(
        uow,
        AgentCreateCommand(
            type=item_type,
            title="Gate",
            parent_id=None if item_type == "project" else PROJECT.id,
            ctx=make_agent_context(),
            fields={"owner_person_id": given} if given else {},
        ),
    )
    assert result.owner_person_id == owner


async def test_a_decider_not_recorded_is_refused() -> None:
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
