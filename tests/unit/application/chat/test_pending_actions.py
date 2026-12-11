"""Tests for the PendingActionStore and proposing a write."""

from datetime import UTC, datetime, timedelta
from typing import cast
from unittest.mock import AsyncMock
import uuid

import pytest

from src.application.chat.pending_actions import (
    PendingAction,
    PendingActionStore,
    pending_action_store,
    propose,
)
from src.domain.exceptions import ActionExpiredError, ForbiddenError
from tests.fixtures.factories import ALICE, BOB


def _action(
    person_id: uuid.UUID = ALICE.id, age: timedelta = timedelta(0)
) -> PendingAction:
    return PendingAction(
        action_id=uuid.uuid4(),
        person_id=person_id,
        tool_name="update_budget",
        tool_input={"group_name": "Food & Dining", "amount": 700},
        description="Set Food & Dining to $700.00",
        details={"group_name": "Food & Dining", "amount": 700},
        commit=AsyncMock(return_value={"budget_id": "b-1"}),
        created_at=datetime.now(UTC) - age,
    )


def _stored(
    store: PendingActionStore,
    person_id: uuid.UUID = ALICE.id,
    age: timedelta = timedelta(0),
) -> PendingAction:
    action = _action(person_id, age)
    store.add(action)
    return action


def test_add_and_claim_succeeds() -> None:
    store = PendingActionStore()
    action = _stored(store)
    claimed = store.claim(action.action_id, ALICE.id)
    assert claimed.action_id == action.action_id
    assert claimed.tool_name == "update_budget"


def test_claim_removes_action() -> None:
    store = PendingActionStore()
    action = _stored(store)
    store.claim(action.action_id, ALICE.id)

    with pytest.raises(ActionExpiredError):
        store.claim(action.action_id, ALICE.id)


def test_claim_wrong_person_raises_forbidden() -> None:
    store = PendingActionStore()
    action = _stored(store, person_id=ALICE.id)

    with pytest.raises(ForbiddenError, match="another person"):
        store.claim(action.action_id, BOB.id)


def test_claim_expired_raises() -> None:
    store = PendingActionStore()
    action = _stored(store, age=timedelta(minutes=6))

    with pytest.raises(ActionExpiredError, match="expired"):
        store.claim(action.action_id, ALICE.id)


def test_cancel_removes_action() -> None:
    store = PendingActionStore()
    action = _stored(store)
    store.cancel(action.action_id, ALICE.id)

    with pytest.raises(ActionExpiredError):
        store.claim(action.action_id, ALICE.id)


def test_cancel_idempotent_on_missing() -> None:
    store = PendingActionStore()
    # Cancelling a nonexistent action should not raise
    store.cancel(uuid.uuid4(), ALICE.id)


def test_cancel_wrong_person_raises_forbidden() -> None:
    store = PendingActionStore()
    action = _stored(store, person_id=ALICE.id)

    with pytest.raises(ForbiddenError):
        store.cancel(action.action_id, BOB.id)


def test_evict_expired_on_add() -> None:
    store = PendingActionStore()
    old = _stored(store, age=timedelta(minutes=10))

    _stored(store)
    assert old.action_id not in store._actions


async def test_run_commits_and_reports_the_confirmed_result() -> None:
    action = _action()

    result = await action.run()

    assert result == {
        "status": "confirmed",
        "description": "Set Food & Dining to $700.00",
        "budget_id": "b-1",
    }
    cast(AsyncMock, action.commit).assert_awaited_once()


def test_propose_stores_the_action_and_commits_nothing() -> None:
    commit = AsyncMock(return_value={})

    reply = propose(
        ALICE, {"x": 1}, "Delete it", {"amount": 5}, commit, tool="delete_budget"
    )

    assert reply["status"] == "pending_confirmation"
    action = pending_action_store.claim(uuid.UUID(str(reply["action_id"])), ALICE.id)
    assert (action.tool_name, action.description) == ("delete_budget", "Delete it")
    assert reply["details"] == {"amount": 5}
    commit.assert_not_awaited()
