"""Remove an item's ``miss_cost``: its words move to the item's notes.

A change's channel can be ``migration``: a change a migration made. Each item with a
value gets one line at the end of its notes, "If the firm due is missed: <value>", on a
new line after notes it has. One change per item records the notes, old to new, by the
system (actor kind ``system``, channel ``migration``, reason ``_WHY``), so the newest
change, and with it the home version, moves. Then the column goes, and
``ck_items_firm_due`` ties only the firm due and who set it.

A downgrade reads this revision's changes back (by ``_WHY``). An item that still has a
firm due gets its value back in its column, and the line leaves its notes, edited since
or not; an item whose firm due was cleared since keeps the line, since its value has no
place. An item with a firm due and no value (given after the upgrade, or blank before
it) gets the empty value, which the earlier release reads. It deletes the changes,
narrows the channels unless another migration's changes still use ``migration``, and
puts back the check as 0021 made it, which every row then meets.

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_FIRM_DUE = "ck_items_firm_due"
_CHANNEL = "ck_changes_channel"
_CHANNELS = "'web', 'chat', 'mcp', 'notice', 'import'"
_LINE = "If the firm due is missed: "
_WHY = "The field for what a missed firm due costs is gone: its words are in the notes"

_MOVE_TO_NOTES = sa.text(
    "WITH moved AS ("
    " UPDATE items AS i SET notes = CASE WHEN o.notes = '' THEN '' "
    " ELSE o.notes || E'\\n' END || :line || o.miss_cost"
    " FROM items AS o WHERE o.id = i.id AND btrim(coalesce(o.miss_cost, '')) <> ''"
    " RETURNING i.id, i.ref, o.notes AS old_notes, i.notes AS new_notes)"
    " INSERT INTO changes (id, at, actor_kind, channel, record_kind, record_id,"
    " field, old_value, new_value, why, state)"
    " SELECT gen_random_uuid()::text, to_char(now() AT TIME ZONE 'UTC',"
    " 'YYYY-MM-DD\"T\"HH24:MI:SS.US\"+00:00\"'), 'system', 'migration', 'item', id,"
    " 'notes', old_notes, new_notes, :why, 'applied' FROM moved ORDER BY ref"
).bindparams(line=_LINE, why=_WHY)

# What the upgrade appended is the new notes past the old ones: the line, after a new
# line when there were notes. The value is that part past its new line and the lead.
_MOVE_BACK = sa.text(
    "UPDATE items AS i SET miss_cost = substr(c.new_value, length(c.old_value)"
    " + CASE WHEN c.old_value = '' THEN 0 ELSE 1 END + length(:line) + 1),"
    " notes = replace(i.notes, substr(c.new_value, length(c.old_value) + 1), '')"
    " FROM changes AS c WHERE c.why = :why AND c.channel = 'migration'"
    " AND c.record_kind = 'item' AND c.field = 'notes' AND c.record_id = i.id"
    " AND i.firm_due IS NOT NULL"
).bindparams(line=_LINE, why=_WHY)
_EMPTY_VALUE = (
    "UPDATE items SET miss_cost = '' WHERE firm_due IS NOT NULL AND miss_cost IS NULL"
)
_DROP_CHANGES = sa.text(
    "DELETE FROM changes WHERE why = :why AND channel = 'migration'"
).bindparams(why=_WHY)
_CHANNEL_IN_USE = "SELECT EXISTS (SELECT 1 FROM changes WHERE channel = 'migration')"


def _channels(values: str) -> None:
    op.drop_constraint(_CHANNEL, "changes", type_="check")
    op.create_check_constraint(_CHANNEL, "changes", f"channel IN ({values})")


def upgrade() -> None:
    _channels(f"{_CHANNELS}, 'migration'")
    op.execute(_MOVE_TO_NOTES)
    op.drop_constraint(_FIRM_DUE, "items", type_="check")
    op.drop_column("items", "miss_cost")
    op.create_check_constraint(
        _FIRM_DUE, "items", "(firm_due IS NULL) = (firm_due_set_by_party_id IS NULL)"
    )


def downgrade() -> None:
    op.drop_constraint(_FIRM_DUE, "items", type_="check")
    op.add_column("items", sa.Column("miss_cost", sa.String(), nullable=True))
    op.execute(_MOVE_BACK)
    op.execute(_EMPTY_VALUE)
    op.execute(_DROP_CHANGES)
    if not op.get_bind().execute(sa.text(_CHANNEL_IN_USE)).scalar():
        _channels(_CHANNELS)
    op.create_check_constraint(
        _FIRM_DUE,
        "items",
        "(firm_due IS NULL) = (firm_due_set_by_party_id IS NULL) "
        "AND (firm_due IS NULL) = (miss_cost IS NULL)",
    )
