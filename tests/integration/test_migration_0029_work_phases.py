"""0029 adds phases and the order fields, refuses them where they do not fit, withdraws
every held change, and downgrades cleanly."""

from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from alembic import command
from src.config.settings import get_settings
from src.infrastructure.persistence.database.db_connection import alembic_config

_ITEM = (
    "INSERT INTO work_items (id, type, title, parent_id, status, created_at, "
    "priority, position) VALUES (:id, :type, 'Item', :parent, 'proposed', "
    "'2026-12-12T00:00:00+00:00', :priority, :position)"
)


@pytest.mark.parametrize(
    ("kind", "priority", "position"),
    [("task", "must", None), ("project", None, 1), ("project", "soon", None)],
)
def test_the_checks_refuse_order_fields_that_do_not_fit(
    kind: str, priority: str | None, position: int | None
) -> None:
    sync_url = get_settings().database.sync_url
    command.downgrade(alembic_config(sync_url), "0028")
    command.upgrade(alembic_config(sync_url), "head")
    engine = create_engine(sync_url)
    project = str(uuid4())
    try:
        with engine.begin() as conn:
            conn.execute(
                text(_ITEM),
                {"id": project, "type": "project", "parent": None,
                 "priority": None, "position": None},
            )  # fmt: skip
        with pytest.raises(IntegrityError, match="ck_work_items"), engine.begin() as c:
            c.execute(
                text(_ITEM),
                {"id": str(uuid4()), "type": kind,
                 "parent": project if kind == "task" else None,
                 "priority": priority, "position": position},
            )  # fmt: skip
    finally:
        with engine.begin() as conn:
            conn.execute(text("TRUNCATE work_items CASCADE"))
        engine.dispose()


_CHANGE = (
    "INSERT INTO tracker_changes (id, at, actor_kind, channel, record_table, "
    "record_id, field, why, source, state, token_name, role) VALUES (:id, "
    "'2026-12-12T00:00:00+00:00', 'agent', 'mcp', 'work_items', :record, 'title', "
    "'Renamed in mail', 'mail 7', :state, 'checker', 'agent-write')"
)


def test_held_changes_are_withdrawn_kept_and_not_applied() -> None:
    sync_url = get_settings().database.sync_url
    config = alembic_config(sync_url)
    command.downgrade(config, "0028")
    engine = create_engine(sync_url)
    held, applied = str(uuid4()), str(uuid4())
    try:
        with engine.begin() as conn:
            for change_id, state in ((held, "held"), (applied, "applied")):
                conn.execute(
                    text(_CHANGE),
                    {"id": change_id, "record": str(uuid4()), "state": state},
                )
        command.upgrade(config, "head")
        with engine.connect() as conn:
            states = dict(
                conn.execute(text("SELECT id, state FROM tracker_changes")).all()
            )
        assert states == {held: "withdrawn", applied: "applied"}
        refused = pytest.raises(IntegrityError, match="ck_tracker_changes_state")
        with refused, engine.begin() as conn:
            conn.execute(
                text(_CHANGE),
                {"id": str(uuid4()), "record": str(uuid4()), "state": "held"},
            )
        command.downgrade(config, "0028")
        with engine.connect() as conn:
            back = conn.execute(
                text("SELECT state FROM tracker_changes WHERE id = :id"), {"id": held}
            ).scalar()
        assert back == "held"
    finally:
        command.upgrade(config, "head")
        with engine.begin() as conn:
            conn.execute(text("TRUNCATE tracker_changes CASCADE"))
        engine.dispose()
