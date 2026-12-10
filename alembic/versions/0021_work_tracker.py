"""Add the work tracker: items, dates, former IDs, links, parties, places, priority
lists, the change log, and the import's record keys.

Rules a constraint can state live here (named CHECKs): allowed types, statuses, picks,
and kinds; a project has no parent and every other item has one (rule 3); an open project
or decision has an owner unless Proposed (rule 2), and only projects and decisions have
one; a firm due, its setter, and its cost of a miss together, and an asked-on date with
waiting (rule 5); a decision with a firm due names a fallback (rule 6); every change says
why, and an agent's change names its source (rule 8). Refs come from a sequence and are
never reused. Nothing has a delete path: links, item places, and dates end by a change.
No money column anywhere (rule 9). Dates and ids are strings, as elsewhere. No data
step: every table starts empty.

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TYPES = "'project', 'task', 'decision', 'option'"
_STATUSES = (
    "'proposed', 'open', 'on_hold', 'done', 'dropped', 'decided', 'final', 'merged'"
)
_OWNERLESS = "'proposed', 'done', 'dropped', 'merged', 'final'"


def _fk(table: str) -> sa.ForeignKey:
    return sa.ForeignKey(f"{table}.id")


def _self_fk(table: str) -> sa.ForeignKey:
    """Checked at commit, so one transaction can add records that name each other."""
    return sa.ForeignKey(f"{table}.id", deferrable=True, initially="DEFERRED")


def upgrade() -> None:
    op.execute("CREATE SEQUENCE work_item_ref_seq START 1")
    op.create_table(
        "parties",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("other_names", sa.String(), nullable=False, server_default=""),
        sa.Column("member_of_id", sa.String(), _self_fk("parties"), nullable=True),
        sa.Column("reach_by_id", sa.String(), _self_fk("parties"), nullable=True),
        sa.Column("trade", sa.String(), nullable=True),
        sa.Column("license", sa.String(), nullable=True),
        sa.Column("referred_by_id", sa.String(), _self_fk("parties"), nullable=True),
        sa.Column("acts_for_person_id", sa.String(), _fk("persons"), nullable=True),
        sa.Column("person_id", sa.String(), _fk("persons"), nullable=True, unique=True),
        sa.CheckConstraint("btrim(name) <> ''", name="ck_parties_name"),
        sa.CheckConstraint(
            "kind IN ('person', 'firm', 'agency', 'group', 'agent', 'other')",
            name="ck_parties_kind",
        ),
    )
    op.create_table(
        "places",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("other_names", sa.String(), nullable=False, server_default=""),
        sa.Column("part_of_id", sa.String(), _self_fk("places"), nullable=True),
        sa.Column("area_key", sa.String(), nullable=True),
        sa.CheckConstraint("btrim(name) <> ''", name="ck_places_name"),
        sa.CheckConstraint(
            "part_of_id IS NULL OR part_of_id <> id", name="ck_places_not_own_part"
        ),
    )
    op.create_table(
        "work_items",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "ref",
            sa.BigInteger(),
            nullable=False,
            unique=True,
            server_default=sa.text("nextval('work_item_ref_seq')"),
        ),
        sa.Column("type", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("parent_id", sa.String(), _self_fk("work_items"), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("owner_person_id", sa.String(), _fk("persons"), nullable=True),
        sa.Column("doer_party_id", sa.String(), _fk("parties"), nullable=True),
        sa.Column("waiting_on_party_id", sa.String(), _fk("parties"), nullable=True),
        sa.Column("asked_on", sa.String(), nullable=True),
        sa.Column("expect_by", sa.String(), nullable=True),
        sa.Column("target", sa.String(), nullable=True),
        sa.Column("firm_due", sa.String(), nullable=True),
        sa.Column(
            "firm_due_set_by_party_id", sa.String(), _fk("parties"), nullable=True
        ),
        sa.Column("miss_cost", sa.String(), nullable=True),
        sa.Column("lead_time_days", sa.Integer(), nullable=True),
        sa.Column("area_key", sa.String(), nullable=True),
        sa.Column("shared_with", sa.String(), nullable=True),
        sa.Column("notes", sa.String(), nullable=False, server_default=""),
        sa.Column("pick", sa.String(), nullable=True),
        sa.Column("decided_by", sa.String(), nullable=True),
        sa.Column("outcome", sa.String(), nullable=True),
        sa.Column(
            "fallback_option_id", sa.String(), _self_fk("work_items"), nullable=True
        ),
        sa.Column("replaces_id", sa.String(), _self_fk("work_items"), nullable=True),
        sa.Column("merged_into_id", sa.String(), _self_fk("work_items"), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.CheckConstraint(f"type IN ({_TYPES})", name="ck_work_items_type"),
        sa.CheckConstraint(f"status IN ({_STATUSES})", name="ck_work_items_status"),
        sa.CheckConstraint("btrim(title) <> ''", name="ck_work_items_title"),
        sa.CheckConstraint(
            "(type = 'project') = (parent_id IS NULL)", name="ck_work_items_parent"
        ),
        sa.CheckConstraint(
            "owner_person_id IS NULL OR type IN ('project', 'decision')",
            name="ck_work_items_owner_kind",
        ),
        sa.CheckConstraint(
            f"type NOT IN ('project', 'decision') OR status IN ({_OWNERLESS}) "
            "OR owner_person_id IS NOT NULL",
            name="ck_work_items_owner",
        ),
        sa.CheckConstraint(
            "(firm_due IS NULL) = (firm_due_set_by_party_id IS NULL) "
            "AND (firm_due IS NULL) = (miss_cost IS NULL)",
            name="ck_work_items_firm_due",
        ),
        sa.CheckConstraint(
            "(waiting_on_party_id IS NULL) = (asked_on IS NULL)",
            name="ck_work_items_waiting",
        ),
        sa.CheckConstraint(
            "(type = 'decision') = (pick IS NOT NULL) AND (pick IS NULL OR pick IN ('one', 'any'))",
            name="ck_work_items_pick",
        ),
        sa.CheckConstraint(
            "type <> 'decision' OR firm_due IS NULL OR fallback_option_id IS NOT NULL",
            name="ck_work_items_fallback",
        ),
        sa.CheckConstraint(
            "(status <> 'final' OR type = 'decision') "
            "AND (status <> 'decided' OR type IN ('decision', 'option'))",
            name="ck_work_items_decision_status",
        ),
        sa.CheckConstraint(
            "(status = 'merged') = (merged_into_id IS NOT NULL)",
            name="ck_work_items_merged",
        ),
        sa.CheckConstraint(
            "shared_with IS NULL OR shared_with IN ('owners', 'viewers')",
            name="ck_work_items_shared_with",
        ),
        sa.CheckConstraint(
            "lead_time_days IS NULL OR lead_time_days >= 0",
            name="ck_work_items_lead_time",
        ),
    )
    op.create_index("ix_work_items_parent", "work_items", ["parent_id"])
    op.create_table(
        "tracker_changes",
        sa.Column("id", sa.String(), primary_key=True),
        # Insertion order, which orders the changes of one write (they share a time).
        sa.Column("seq", sa.BigInteger(), sa.Identity(), nullable=False, unique=True),
        sa.Column("at", sa.String(), nullable=False),
        sa.Column("actor_kind", sa.String(), nullable=False),
        sa.Column("person_id", sa.String(), _fk("persons"), nullable=True),
        sa.Column("for_person_id", sa.String(), _fk("persons"), nullable=True),
        sa.Column("token_name", sa.String(), nullable=True),
        sa.Column("role", sa.String(), nullable=True),
        sa.Column("channel", sa.String(), nullable=False),
        sa.Column("record_table", sa.String(), nullable=False),
        sa.Column("record_id", sa.String(), nullable=False),
        sa.Column("field", sa.String(), nullable=False),
        sa.Column("value_read", sa.String(), nullable=True),
        sa.Column("old_value", sa.String(), nullable=True),
        sa.Column("new_value", sa.String(), nullable=True),
        sa.Column("why", sa.String(), nullable=False),
        sa.Column("source", sa.String(), nullable=True),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column(
            "reverses_change_id", sa.String(), _fk("tracker_changes"), nullable=True
        ),
        sa.CheckConstraint("btrim(why) <> ''", name="ck_tracker_changes_why"),
        sa.CheckConstraint(
            "actor_kind <> 'agent' OR btrim(coalesce(source, '')) <> ''",
            name="ck_tracker_changes_agent_source",
        ),
        sa.CheckConstraint(
            "actor_kind IN ('person', 'agent', 'import', 'system')",
            name="ck_tracker_changes_actor_kind",
        ),
        sa.CheckConstraint(
            "channel IN ('web', 'chat', 'mcp', 'notice', 'import')",
            name="ck_tracker_changes_channel",
        ),
        sa.CheckConstraint(
            "state IN ('applied', 'held', 'settled', 'undone')",
            name="ck_tracker_changes_state",
        ),
    )
    op.create_index("ix_tracker_changes_record", "tracker_changes", ["record_id", "at"])
    op.create_index("ix_tracker_changes_state", "tracker_changes", ["state"])
    op.create_table(
        "work_item_dates",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("item_id", sa.String(), _fk("work_items"), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("value", sa.String(), nullable=True),
        sa.Column("source", sa.String(), nullable=False, server_default=""),
        sa.Column("confirmed_on", sa.String(), nullable=True),
        sa.UniqueConstraint("item_id", "kind", name="uq_work_item_dates_kind"),
        sa.CheckConstraint(
            "kind IN ('start', 'finish', 'booked', 'started')",
            name="ck_work_item_dates_kind",
        ),
    )
    op.create_table(
        "work_item_former_ids",
        sa.Column("former_id", sa.String(), primary_key=True),
        sa.Column("item_id", sa.String(), _fk("work_items"), nullable=False),
        sa.CheckConstraint(
            "btrim(former_id) <> ''", name="ck_work_item_former_ids_value"
        ),
    )
    op.create_table(
        "work_links",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("item_id", sa.String(), _fk("work_items"), nullable=False),
        sa.Column("blocker_id", sa.String(), _fk("work_items"), nullable=False),
        sa.Column(
            "added_change_id", sa.String(), _fk("tracker_changes"), nullable=True
        ),
        sa.Column(
            "ended_change_id", sa.String(), _fk("tracker_changes"), nullable=True
        ),
        sa.CheckConstraint("item_id <> blocker_id", name="ck_work_links_not_self"),
    )
    op.create_index(
        "uq_work_links_active",
        "work_links",
        ["item_id", "blocker_id"],
        unique=True,
        postgresql_where=sa.text("ended_change_id IS NULL"),
    )
    op.create_table(
        "work_item_places",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("item_id", sa.String(), _fk("work_items"), nullable=False),
        sa.Column("place_id", sa.String(), _fk("places"), nullable=False),
        sa.Column(
            "ended_change_id", sa.String(), _fk("tracker_changes"), nullable=True
        ),
    )
    op.create_index(
        "uq_work_item_places_active",
        "work_item_places",
        ["item_id", "place_id"],
        unique=True,
        postgresql_where=sa.text("ended_change_id IS NULL"),
    )
    op.create_table(
        "priority_lists",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("writer_person_id", sa.String(), _fk("persons"), nullable=False),
        sa.Column("written_at", sa.String(), nullable=False),
    )
    op.create_table(
        "priority_list_steps",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("list_id", sa.String(), _fk("priority_lists"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("text", sa.String(), nullable=False),
        sa.UniqueConstraint(
            "list_id", "position", name="uq_priority_list_steps_position"
        ),
        sa.CheckConstraint("btrim(text) <> ''", name="ck_priority_list_steps_text"),
    )
    op.create_table(
        "priority_list_step_items",
        sa.Column("step_id", sa.String(), _fk("priority_list_steps"), primary_key=True),
        sa.Column("item_id", sa.String(), _fk("work_items"), primary_key=True),
    )
    # Each imported record's key, as the importer named it, so the same record sent
    # again is counted unchanged and adds nothing.
    op.create_table(
        "tracker_import_keys",
        sa.Column("kind", sa.String(), primary_key=True),
        sa.Column("key", sa.String(), primary_key=True),
        sa.Column("record_id", sa.String(), nullable=False),
        sa.Column("imported_at", sa.String(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('items', 'links', 'parties', 'places', 'changes')",
            name="ck_tracker_import_keys_kind",
        ),
    )


def downgrade() -> None:
    for table in (
        "tracker_import_keys",
        "priority_list_step_items",
        "priority_list_steps",
        "priority_lists",
        "work_item_places",
        "work_links",
        "work_item_former_ids",
        "work_item_dates",
        "tracker_changes",
        "work_items",
        "places",
        "parties",
    ):
        op.drop_table(table)
    op.execute("DROP SEQUENCE work_item_ref_seq")
