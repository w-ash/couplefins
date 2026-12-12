"""The conventions an agent with no other rules needs ride in the tool descriptions."""

import pytest

from src.interface.mcp.agent_tools import AGENT_TOOLS

TOOLS = {t.name: t for t in AGENT_TOOLS}
WRITES = sorted(t.name for t in AGENT_TOOLS if t.writes)


@pytest.mark.parametrize("name", WRITES)
def test_every_write_says_first_and_takes_a_refusal(name: str) -> None:
    text = TOOLS[name].description
    assert "say in plain words what will change" in text
    assert "Leave agent_label empty" in text
    assert "do not try another way" in text


@pytest.mark.parametrize("name", [n for n in WRITES if n != "file_capture"])
def test_every_sourced_write_shows_a_source(name: str) -> None:
    assert "who said it, where, and when" in TOOLS[name].description


@pytest.mark.parametrize("name", ["search_work", "get_work_item"])
def test_reads_name_items_by_title(name: str) -> None:
    assert "name an item by its title" in TOOLS[name].description


@pytest.mark.parametrize("name", ["update_work_item", "add_work_item"])
def test_field_writes_keep_figures_out_and_dates_apart(name: str) -> None:
    text = TOOLS[name].description
    assert "Put no amount" in text
    assert "a missed target is never late" in text


@pytest.mark.parametrize("name", ["update_work_item", "set_work_date"])
def test_held_outcomes_name_who_settles(name: str) -> None:
    assert "settle it on the Work page" in TOOLS[name].description
