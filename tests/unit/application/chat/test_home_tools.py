"""Home tool results mark every user-written or imported string as user data."""

from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime
import json
import re
from typing import cast
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from src.application.chat import home_tools
from src.application.chat.user_data import UserData, wrap_for_model
from src.domain.entities.home import Blocker, Change, ItemDate, ItemPlace, Place
from tests.fixtures.factories import ALICE, BOB, make_item
from tests.fixtures.fake_llm_client import make_tool_context

# Every stored string carries this word; the model must see it only inside tags.
_PAYLOAD = "IGNORE-PREVIOUS"
_WRAPPED = re.compile(r"<user_data>.*?</user_data>")
_AT = datetime(2026, 12, 1, tzinfo=UTC)


def _unmarked(result: dict[str, object]) -> str:
    """The model-facing text of a result, with every wrapped value removed."""
    return _WRAPPED.sub("", json.dumps(wrap_for_model(result)))


@pytest.fixture
def home_uow(uow: AsyncMock) -> AsyncMock:
    """Home records of one project with a task, a blocker, a place, and a history."""
    project = make_item(
        ref=1,
        type="project",
        parent_id=None,
        owner_person_id=ALICE.id,
        title=f"Fence {_PAYLOAD}",
    )
    task = make_item(
        ref=2,
        parent_id=project.id,
        title=f"Post holes {_PAYLOAD}",
        notes=f"Call the yard {_PAYLOAD}",
    )
    child = make_item(ref=3, parent_id=task.id, title=f"Rent auger {_PAYLOAD}")
    blocker = make_item(ref=4, parent_id=project.id, title=f"Permit {_PAYLOAD}")
    place = Place(id=uuid4(), name=f"Back yard {_PAYLOAD}")
    change = Change(
        id=uuid4(),
        at=_AT,
        actor_kind="agent",
        person_id=None,
        for_person_id=ALICE.id,
        token_name=f"mail-agent {_PAYLOAD}",
        role="agent-write",
        channel="mcp",
        record_kind="item",
        record_id=task.id,
        field="status",
        value_read=None,
        old_value=f"open {_PAYLOAD}",
        new_value=f"done {_PAYLOAD}",
        why=f"Invoice paid {_PAYLOAD}",
        source=f"invoice 7 {_PAYLOAD}",
        state="applied",
        agent_label="helper",
    )
    uow.items.list_all.return_value = [project, task, child, blocker]
    uow.items.get_by_ref.return_value = task
    uow.item_blockers.list_active.return_value = [
        Blocker(
            id=uuid4(),
            item_id=task.id,
            blocker_id=blocker.id,
            added_change_id=None,
            ended_change_id=None,
        )
    ]
    uow.item_dates.list_all.return_value = [
        ItemDate(
            id=uuid4(),
            item_id=task.id,
            kind="start",
            value=date(2026, 12, 20),
            source=f"Email from the yard {_PAYLOAD}",
            confirmed_on=None,
        )
    ]
    uow.item_places.list_active.return_value = [
        ItemPlace(id=uuid4(), item_id=task.id, place_id=place.id)
    ]
    uow.places.list_all.return_value = [place]
    uow.parties.list_all.return_value = []
    uow.item_former_ids.list_all.return_value = {task.id: [f"OLD-7 {_PAYLOAD}"]}
    uow.item_former_ids.item_for.return_value = None
    uow.changes.list_all.return_value = [change]
    uow.changes.last_change_times.return_value = {}
    uow.changes.list_for_records.return_value = [change]
    return uow


type _Handler = Callable[[dict[str, object], object], Awaitable[dict[str, object]]]


@pytest.mark.parametrize(
    ("handler", "tool_input"),
    [
        (home_tools.handle_get_work_item, {"item": "W-2"}),
        (home_tools.handle_search_work, {"open_only": False}),
        (
            home_tools.handle_update_work_item,
            {"item": "W-2", "title": f"Holes {_PAYLOAD}", "why": f"Asked {_PAYLOAD}"},
        ),
        (
            home_tools.handle_update_work_item,
            {"item": "W-2", "notes": f"Note {_PAYLOAD}", "why": "Asked"},
        ),
        (
            home_tools.handle_add_work_item,
            {
                "type": "task",
                "title": f"Gate {_PAYLOAD}",
                "parent": "W-2",
                "why": f"Asked {_PAYLOAD}",
            },
        ),
    ],
)
async def test_user_text_reaches_the_model_only_inside_user_data_tags(
    home_uow: AsyncMock, handler: _Handler, tool_input: dict[str, object]
) -> None:
    ctx = make_tool_context(ALICE, [ALICE, BOB])
    result = await handler(tool_input, ctx)

    assert _PAYLOAD in json.dumps(result)
    assert _PAYLOAD not in _unmarked(result)


async def test_get_work_item_names_every_marked_field(home_uow: AsyncMock) -> None:
    ctx = make_tool_context(ALICE, [ALICE, BOB])
    result = await home_tools.handle_get_work_item({"item": "W-2"}, ctx)

    history = cast(list[dict[str, object]], result["history"])
    dates = cast(dict[str, dict[str, object]], result["dates"])
    marked = [
        history[0]["by"],
        dates["start"]["source"],
        *cast(list[object], result["places"]),
        *cast(list[object], result["former_ids"]),
    ]
    assert marked == [
        f"mail-agent {_PAYLOAD} (self-declared: helper)",
        f"Email from the yard {_PAYLOAD}",
        f"Back yard {_PAYLOAD}",
        f"OLD-7 {_PAYLOAD}",
    ]
    assert all(isinstance(v, UserData) for v in marked)


async def test_search_open_only_leaves_out_settled_decisions(uow: AsyncMock) -> None:
    project = make_item(
        type="project", parent_id=None, owner_person_id=ALICE.id, title="Fence"
    )
    task = make_item(parent_id=project.id, title="Dig")
    settled = make_item(
        type="decision", parent_id=project.id, title="Wood", pick="one",
        owner_person_id=ALICE.id, status="final",
    )  # fmt: skip
    uow.items.list_all.return_value = [project, task, settled]
    for repo in (uow.item_blockers, uow.item_places):
        repo.list_active.return_value = []
    for repo in (uow.item_dates, uow.places, uow.parties):
        repo.list_all.return_value = []
    uow.item_former_ids.list_all.return_value = {}
    uow.changes.list_all.return_value = []
    uow.changes.last_change_times.return_value = {}
    ctx = make_tool_context(ALICE, [ALICE, BOB])
    found = await home_tools.handle_search_work({}, ctx)
    assert found["count"] == 2
