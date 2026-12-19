"""Where an item opens on the Home pages, for the links in agents' replies."""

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
ORPHAN = make_item()


@pytest.mark.parametrize(
    ("item", "path"),
    [
        (PROJECT, f"/home/projects/{PROJECT.id}"),
        (DECISION, f"/home/decisions/{DECISION.id}"),
        (OPTION, f"/home/decisions/{DECISION.id}"),
        (PENDING, f"/home/decisions/{DECISION.id}"),
        (TASK, f"/home/tasks/{TASK.id}"),
        (STEP, f"/home/tasks/{STEP.id}"),
        (WAITING, f"/home/tasks/{WAITING.id}"),
        (ORPHAN, f"/home/tasks/{ORPHAN.id}"),
    ],
)
def test_each_item_opens_on_its_own_page_an_option_on_its_decisions(
    item: Item, path: str
) -> None:
    assert item_path(item) == path


def test_a_party_and_a_place_open_on_their_pages() -> None:
    assert app_links.party_path(ALICE.id) == f"/home/people/{ALICE.id}"
    assert app_links.place_path(ALICE.id) == f"/home/places/{ALICE.id}"


def test_app_url_prefixes_the_canonical_host(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Settings:
        canonical_host: str | None = "couplefins.com"

    monkeypatch.setattr(app_links, "get_settings", _Settings)
    assert app_links.app_url("/home/review") == "https://couplefins.com/home/review"
    _Settings.canonical_host = None
    assert app_links.app_url("/home/review") == "/home/review"
