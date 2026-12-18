"""Rename the home records' tables, constraints, and record kinds to the home vocabulary.

Tables: ``work_items`` to ``items``, ``work_item_dates`` to ``item_dates``,
``work_item_former_ids`` to ``item_former_ids``, ``work_links`` to ``item_blockers``,
``work_item_places`` to ``item_places``, ``work_phases`` to ``phases``,
``work_captures`` to ``captures``, and ``tracker_changes`` to ``changes``. ``parties``,
``places``, and ``notice_events`` keep their names.

Every constraint and index named after an old table takes the new table's name: the
named ones (``ck_``, ``uq_``, ``ix_``, ``fk_``) and the ones Postgres named (``_pkey``,
``_key``, ``_fkey``, and, where Postgres names them, ``_not_null``). They are read from the
catalog, so a server that does not name NOT NULL constraints is served too. The sequences
``work_item_ref_seq`` and ``tracker_changes_seq_seq`` take the new names.

``changes.record_table`` becomes ``record_kind``, and its values become the record
nouns: ``item``, ``blocker``, ``item_date``, ``item_place``, ``party``, ``place``,
``phase``, and ``capture``. A downgrade reverses all of it.

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-18
"""

from collections.abc import Mapping, Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0032"
down_revision: str | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES: Mapping[str, str] = {
    "work_items": "items",
    "work_item_dates": "item_dates",
    "work_item_former_ids": "item_former_ids",
    "work_links": "item_blockers",
    "work_item_places": "item_places",
    "work_phases": "phases",
    "work_captures": "captures",
    "tracker_changes": "changes",
}

_SEQUENCES: Mapping[str, str] = {
    "work_item_ref_seq": "item_ref_seq",
    "tracker_changes_seq_seq": "changes_seq_seq",
}

_KINDS: Mapping[str, str] = {
    "work_items": "item",
    "work_links": "blocker",
    "work_item_dates": "item_date",
    "work_item_places": "item_place",
    "work_phases": "phase",
    "work_captures": "capture",
    "parties": "party",
    "places": "place",
}

_PREFIXES = ("ck_", "uq_", "ix_", "fk_", "")

# The indexes that back no constraint; a constraint's index takes the constraint's name.
_LONE_INDEXES = sa.text(
    "SELECT i.indexname FROM pg_indexes i WHERE i.schemaname = current_schema() "
    "AND i.tablename = :table AND NOT EXISTS (SELECT 1 FROM pg_constraint c "
    "WHERE c.conname = i.indexname AND c.conrelid = :table ::regclass)"
)
_CONSTRAINTS = sa.text(
    "SELECT conname FROM pg_constraint WHERE conrelid = :table ::regclass"
)


def _renamed(name: str, old: str, new: str, column: tuple[str, str]) -> str | None:
    """The name with the old table's name changed to the new one's, and the renamed
    ``column`` (old, new) with it; None when the name does not start with the old
    table's name."""
    for prefix in _PREFIXES:
        if name.startswith(f"{prefix}{old}_"):
            renamed = f"{prefix}{new}_{name.removeprefix(f'{prefix}{old}_')}"
            return renamed.replace(*column)
    return None


def _rename_all(
    tables: Mapping[str, str],
    sequences: Mapping[str, str],
    column: tuple[str, str],
) -> None:
    bind = op.get_bind()
    for old, new in tables.items():
        op.rename_table(old, new)
        for (name,) in bind.execute(_CONSTRAINTS, {"table": new}):
            if (to := _renamed(name, old, new, column)) is not None:
                op.execute(f'ALTER TABLE "{new}" RENAME CONSTRAINT "{name}" TO "{to}"')
        for (name,) in bind.execute(_LONE_INDEXES, {"table": new}):
            if (to := _renamed(name, old, new, column)) is not None:
                op.execute(f'ALTER INDEX "{name}" RENAME TO "{to}"')
    for old, new in sequences.items():
        op.execute(f'ALTER SEQUENCE "{old}" RENAME TO "{new}"')


_REWRITE_KIND = sa.text(
    "UPDATE changes SET record_kind = :new WHERE record_kind = :old"
)


def _rewrite_kinds(kinds: Mapping[str, str]) -> None:
    for old, new in kinds.items():
        op.execute(_REWRITE_KIND.bindparams(old=old, new=new))


def upgrade() -> None:
    # The column first, so its Postgres-named NOT NULL takes the new name with the rest.
    op.alter_column("tracker_changes", "record_table", new_column_name="record_kind")
    _rename_all(_TABLES, _SEQUENCES, ("record_table", "record_kind"))
    _rewrite_kinds(_KINDS)


def downgrade() -> None:
    _rewrite_kinds({new: old for old, new in _KINDS.items()})
    op.alter_column("changes", "record_kind", new_column_name="record_table")
    _rename_all(
        {new: old for old, new in _TABLES.items()},
        {new: old for old, new in _SEQUENCES.items()},
        ("record_kind", "record_table"),
    )
