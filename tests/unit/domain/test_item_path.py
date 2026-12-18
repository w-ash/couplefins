"""Where an item opens on the Home pages, for the links in agents' replies."""

from uuid import UUID

import attrs
import pytest

from src.application.use_cases._shared import app_links
from src.domain.entities.home import Item, item_path
from tests.fixtures.factories import ALICE, make_item

PROJECT = make_item(type="project", parent_id=None, owner_person_id=ALICE.id)
DECISION = make_item(
    type="decision", parent_id=PROJECT.id, pick="one", owner_person_id=ALICE.id
)
OPTION = make_item(type="option", parent_id=DECISION.id, status="decided")
PENDING = make_item(type="option", parent_id=DECISION.id)
WAITING = make_item(parent_id=PENDING.id)
TASK = make_item(parent_id=PROJECT.id)
STEP = make_item(parent_id=TASK.id)
WORK = make_item(parent_id=OPTION.id)


def _items(*extra: Item) -> dict[UUID, Item]:
    every = (PROJECT, DECISION, OPTION, PENDING, WAITING, TASK, STEP, WORK, *extra)
    return {i.id: i for i in every}


@pytest.mark.parametrize(
    ("item", "path"),
    [
        (PROJECT, f"/home/projects/{PROJECT.id}"),
        (DECISION, f"/home/decisions/{DECISION.id}"),
        (OPTION, f"/home/decisions/{DECISION.id}"),
        (TASK, f"/home/projects/{PROJECT.id}#item-{TASK.id}"),
        (STEP, f"/home/projects/{PROJECT.id}#item-{STEP.id}"),
        (WORK, f"/home/projects/{PROJECT.id}#item-{WORK.id}"),
        (WAITING, f"/home/decisions/{DECISION.id}"),
    ],
)
def test_each_item_opens_where_the_home_pages_show_it(item: Item, path: str) -> None:
    assert item_path(item, _items()) == path


def test_an_item_with_no_project_above_opens_the_home_page() -> None:
    orphan = make_item()
    assert item_path(orphan, _items(orphan)) == "/home"


def test_a_parent_loop_stops_the_walk() -> None:
    a = make_item()
    b = make_item(parent_id=a.id)
    looped = attrs.evolve(a, parent_id=b.id)
    assert item_path(looped, _items(looped, b)) == "/home"


def test_app_url_prefixes_the_canonical_host(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Settings:
        canonical_host: str | None = "couplefins.com"

    monkeypatch.setattr(app_links, "get_settings", _Settings)
    assert app_links.app_url("/home/review") == "https://couplefins.com/home/review"
    _Settings.canonical_host = None
    assert app_links.app_url("/home/review") == "/home/review"
