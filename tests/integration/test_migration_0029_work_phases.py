"""0029 adds phases and the order fields, refuses them where they do not fit, and
downgrades cleanly."""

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
