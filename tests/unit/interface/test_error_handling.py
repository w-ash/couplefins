"""A database refusal by a home constraint gets that constraint's plain words."""

from types import SimpleNamespace

import pytest
from sqlalchemy.exc import IntegrityError

from src.interface.api.error_handling import constraint_message


def _refused(constraint: str | None) -> IntegrityError:
    """A refusal as the asyncpg dialect wraps it: the driver's error names the
    constraint."""
    driver = SimpleNamespace(constraint_name=constraint)
    return IntegrityError("INSERT", {}, SimpleNamespace(driver_exception=driver))


@pytest.mark.parametrize(
    ("name", "message"),
    [
        ("ck_items_owner", "An open project or decision needs an owner"),
        ("ck_items_owner_kind", "Only projects and decisions have an owner"),
        ("uq_item_blockers_active", "That blocker already exists"),
    ],
)
def test_a_constraint_is_matched_by_its_whole_name(name: str, message: str) -> None:
    assert constraint_message(_refused(name)) == message


@pytest.mark.parametrize("name", ["ck_items_owner_x", None])
def test_another_constraint_has_no_words(name: str | None) -> None:
    assert constraint_message(_refused(name)) is None
