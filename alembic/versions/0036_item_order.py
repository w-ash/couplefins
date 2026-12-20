"""Number the items of every group: a project's group is its phase and priority, any
other item's its parent.

``position`` was for items under another alone, with gaps and ties, and an item could
have none. Now each group runs 0, 1, 2, with no gap and no tie, over every item in it
whatever its status, so no item is left without a position. The numbers keep the order
the Home pages showed:

- Projects: open ones underway, then the other open ones, then the rest; in each by
  forecast (none last), title, and ref. A project is underway when a task under it is
  done or has a started date. Its forecast is the latest finish date of its open tasks,
  without those under an option not chosen.
- Items under another: by their position (none last), then when they were added.

No change is recorded: the numbering belongs to no one record, and a change names one.
So the home version does not move, and a copy of the export needs one full fetch.

A downgrade takes the projects' positions away, and their order is lost. The other items
keep their new numbers.

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-19
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_POSITION_KIND = "ck_items_position_kind"

_NUMBER_PROJECTS = """
WITH RECURSIVE under (project_id, id, inactive) AS (
    SELECT id, id, false FROM items WHERE parent_id IS NULL
    UNION ALL
    SELECT u.project_id, i.id,
           u.inactive OR (p.type = 'option' AND p.status IN ('open', 'dropped'))
    FROM under AS u JOIN items AS p ON p.id = u.id JOIN items AS i ON i.parent_id = p.id
),
work AS (
    SELECT u.project_id,
           bool_or(t.status = 'done' OR started.value IS NOT NULL) AS underway,
           max(finish.value) FILTER (
               WHERE NOT u.inactive
               AND t.status NOT IN ('done', 'dropped', 'merged', 'proposed')
           ) AS forecast
    FROM under AS u JOIN items AS t ON t.id = u.id AND t.type = 'task'
    LEFT JOIN item_dates AS started ON started.item_id = t.id
        AND started.kind = 'started'
    LEFT JOIN item_dates AS finish ON finish.item_id = t.id AND finish.kind = 'finish'
    GROUP BY u.project_id
),
placed AS (
    SELECT p.id, row_number() OVER (
        PARTITION BY p.phase_id, p.priority
        ORDER BY CASE WHEN p.status <> 'open' THEN 2 WHEN w.underway THEN 0 ELSE 1 END,
                 w.forecast NULLS LAST, p.title COLLATE "C", p.ref
    ) - 1 AS position
    FROM items AS p LEFT JOIN work AS w ON w.project_id = p.id
    WHERE p.parent_id IS NULL
)
UPDATE items SET position = placed.position FROM placed WHERE placed.id = items.id
"""

_NUMBER_THE_REST = """
WITH placed AS (
    SELECT id, row_number() OVER (
        PARTITION BY parent_id
        ORDER BY position NULLS LAST, created_at::timestamptz, ref
    ) - 1 AS position
    FROM items WHERE parent_id IS NOT NULL
)
UPDATE items SET position = placed.position FROM placed WHERE placed.id = items.id
"""


def upgrade() -> None:
    op.drop_constraint(_POSITION_KIND, "items", type_="check")
    op.execute(_NUMBER_PROJECTS)
    op.execute(_NUMBER_THE_REST)


def downgrade() -> None:
    op.execute("UPDATE items SET position = NULL WHERE parent_id IS NULL")
    op.create_check_constraint(
        _POSITION_KIND, "items", "parent_id IS NOT NULL OR position IS NULL"
    )
