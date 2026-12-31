"""An agent's new item lands open at once, a project or decision with an owner; its
Reopen needs the owner's words."""

from unittest.mock import AsyncMock
from uuid import UUID

from attrs import evolve
import pytest

from src.application.use_cases.home.agent_writes import (
    AgentCreateCommand,
    agent_create_item,
    agent_reopen,
)
from src.domain.entities.home import NOT_RECORDED, Item, ItemType
from src.domain.exceptions import ValidationError
from tests.fixtures.factories import ALICE, BOB, make_agent_context, make_item
from tests.fixtures.mocks import make_mock_uow

PROJECT = make_item(
    type="project", title="Shed", parent_id=None, owner_person_id=ALICE.id
)


def _uow() -> AsyncMock:
    uow = make_mock_uow()
    uow.items.get_by_id.return_value = PROJECT
    uow.items.next_refs.return_value = [7]
    uow.items.save.side_effect = lambda item: item
    return uow


@pytest.mark.parametrize("item_type", ["task", "project", "decision", "option"])
async def test_a_new_item_lands_open(item_type: ItemType) -> None:
    uow = _uow()
    if item_type == "option":
        uow.items.get_by_id.return_value = make_item(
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
    saved: Item = uow.items.save.call_args.args[0]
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
    with pytest.raises(ValidationError, match="imported in v1"):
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


@pytest.mark.parametrize(
    ("why", "quotes"),
    [
        ('Alice asked: "reopen the deck"', True),
        ("Alice asked: “reopen the deck”", True),
        ("Alice asked: “reopen “Which wood” please”", True),
        ("Alice asked to reopen the deck", False),
        ("The deck's price changed, it's worth another look", False),
        ('Alice asked: ""', False),
        ('Alice asked: " ... "', False),
        ('The 6" posts are gone', False),
        ('It fits 12" and 14" posts now', False),
        ('Reopening "Which wood", since prices changed', False),
        ('Reopening "Which wood": Alice said "look at it again"', True),
    ],
)
async def test_a_reopen_needs_the_owners_words_in_quotes(
    why: str, quotes: bool
) -> None:
    uow = _uow()
    decision = make_item(
        type="decision",
        title="Which wood",
        parent_id=PROJECT.id,
        pick="one",
        status="final",
        owner_person_id=ALICE.id,
    )
    uow.items.get_by_ref.return_value = decision
    uow.items.get_by_id.return_value = decision
    uow.items.list_all.return_value = [PROJECT, decision]
    ctx = evolve(make_agent_context(), why=why)
    if quotes:
        assert (await agent_reopen(uow, ctx, "W-1")).decision.status == "open"
    else:
        with pytest.raises(ValidationError, match="owner's own words"):
            await agent_reopen(uow, ctx, "W-1")
        uow.items.save.assert_not_awaited()
