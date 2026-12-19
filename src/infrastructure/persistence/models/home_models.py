"""Tables of the home records. Each constraint is named in the migrations."""

from sqlalchemy import BigInteger, ForeignKey, Identity, Integer, Sequence, String
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.persistence.models.base import Base

ITEM_REF_SEQ = Sequence("item_ref_seq")


def _fk(table: str) -> ForeignKey:
    return ForeignKey(f"{table}.id")


def _self_fk(table: str) -> ForeignKey:
    return ForeignKey(f"{table}.id", deferrable=True, initially="DEFERRED")


class PartyModel(Base):
    __tablename__ = "parties"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    kind: Mapped[str] = mapped_column(String, nullable=False)
    # One name per line.
    other_names: Mapped[str] = mapped_column(String, nullable=False, server_default="")
    member_of_id: Mapped[str | None] = mapped_column(String, _self_fk("parties"))
    reach_by_id: Mapped[str | None] = mapped_column(String, _self_fk("parties"))
    trade: Mapped[str | None] = mapped_column(String)
    license: Mapped[str | None] = mapped_column(String)
    referred_by_id: Mapped[str | None] = mapped_column(String, _self_fk("parties"))
    person_id: Mapped[str | None] = mapped_column(String, _fk("persons"), unique=True)
    merged_into_id: Mapped[str | None] = mapped_column(String, _self_fk("parties"))


class PlaceModel(Base):
    __tablename__ = "places"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    other_names: Mapped[str] = mapped_column(String, nullable=False, server_default="")
    part_of_id: Mapped[str | None] = mapped_column(String, _self_fk("places"))
    area_key: Mapped[str | None] = mapped_column(String)


class PhaseModel(Base):
    __tablename__ = "phases"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    starts_on: Mapped[str | None] = mapped_column(String)
    ends_on: Mapped[str | None] = mapped_column(String)


class ItemModel(Base):
    __tablename__ = "items"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    ref: Mapped[int] = mapped_column(
        BigInteger,
        ITEM_REF_SEQ,
        nullable=False,
        unique=True,
        server_default=ITEM_REF_SEQ.next_value(),
    )
    type: Mapped[str] = mapped_column(String, nullable=False)
    title: Mapped[str] = mapped_column(String, nullable=False)
    parent_id: Mapped[str | None] = mapped_column(String, _self_fk("items"))
    status: Mapped[str] = mapped_column(String, nullable=False)
    owner_person_id: Mapped[str | None] = mapped_column(String, _fk("persons"))
    doer_party_id: Mapped[str | None] = mapped_column(String, _fk("parties"))
    waiting_on_party_id: Mapped[str | None] = mapped_column(String, _fk("parties"))
    asked_on: Mapped[str | None] = mapped_column(String)
    expect_by: Mapped[str | None] = mapped_column(String)
    target: Mapped[str | None] = mapped_column(String)
    firm_due: Mapped[str | None] = mapped_column(String)
    firm_due_set_by_party_id: Mapped[str | None] = mapped_column(String, _fk("parties"))
    lead_time_days: Mapped[int | None] = mapped_column(Integer)
    area_key: Mapped[str | None] = mapped_column(String)
    shared_with: Mapped[str | None] = mapped_column(String)
    notes: Mapped[str] = mapped_column(String, nullable=False, server_default="")
    pick: Mapped[str | None] = mapped_column(String)
    decided_by: Mapped[str | None] = mapped_column(String)
    outcome: Mapped[str | None] = mapped_column(String)
    fallback_option_id: Mapped[str | None] = mapped_column(String, _self_fk("items"))
    replaces_id: Mapped[str | None] = mapped_column(String, _self_fk("items"))
    merged_into_id: Mapped[str | None] = mapped_column(String, _self_fk("items"))
    phase_id: Mapped[str | None] = mapped_column(String, _fk("phases"))
    priority: Mapped[str | None] = mapped_column(String)
    position: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[str] = mapped_column(String, nullable=False)


class ChangeModel(Base):
    __tablename__ = "changes"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    # Insertion order, set by the database; orders the changes of one write.
    seq: Mapped[int] = mapped_column(
        BigInteger, Identity(), nullable=False, unique=True
    )
    at: Mapped[str] = mapped_column(String, nullable=False)
    actor_kind: Mapped[str] = mapped_column(String, nullable=False)
    person_id: Mapped[str | None] = mapped_column(String, _fk("persons"))
    for_person_id: Mapped[str | None] = mapped_column(String, _fk("persons"))
    token_name: Mapped[str | None] = mapped_column(String)
    role: Mapped[str | None] = mapped_column(String)
    # Self-declared by the agent: not proof of who wrote.
    agent_label: Mapped[str | None] = mapped_column(String)
    channel: Mapped[str] = mapped_column(String, nullable=False)
    record_kind: Mapped[str] = mapped_column(String, nullable=False)
    record_id: Mapped[str] = mapped_column(String, nullable=False)
    field: Mapped[str] = mapped_column(String, nullable=False)
    value_read: Mapped[str | None] = mapped_column(String)
    old_value: Mapped[str | None] = mapped_column(String)
    new_value: Mapped[str | None] = mapped_column(String)
    why: Mapped[str] = mapped_column(String, nullable=False)
    source: Mapped[str | None] = mapped_column(String)
    state: Mapped[str] = mapped_column(String, nullable=False)
    reverses_change_id: Mapped[str | None] = mapped_column(String, _fk("changes"))
    settled_by_person_id: Mapped[str | None] = mapped_column(String, _fk("persons"))
    settled_at: Mapped[str | None] = mapped_column(String)
    settled_outcome: Mapped[str | None] = mapped_column(String)


class ItemDateModel(Base):
    __tablename__ = "item_dates"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    item_id: Mapped[str] = mapped_column(String, _fk("items"), nullable=False)
    kind: Mapped[str] = mapped_column(String, nullable=False)
    value: Mapped[str | None] = mapped_column(String)
    source: Mapped[str] = mapped_column(String, nullable=False, server_default="")
    confirmed_on: Mapped[str | None] = mapped_column(String)


class ItemFormerIdModel(Base):
    __tablename__ = "item_former_ids"

    former_id: Mapped[str] = mapped_column(String, primary_key=True)
    item_id: Mapped[str] = mapped_column(String, _fk("items"), nullable=False)


class ItemBlockerModel(Base):
    __tablename__ = "item_blockers"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    item_id: Mapped[str] = mapped_column(String, _fk("items"), nullable=False)
    blocker_id: Mapped[str] = mapped_column(String, _fk("items"), nullable=False)
    added_change_id: Mapped[str | None] = mapped_column(String, _fk("changes"))
    ended_change_id: Mapped[str | None] = mapped_column(String, _fk("changes"))


class ItemPlaceModel(Base):
    __tablename__ = "item_places"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    item_id: Mapped[str] = mapped_column(String, _fk("items"), nullable=False)
    place_id: Mapped[str] = mapped_column(String, _fk("places"), nullable=False)
    ended_change_id: Mapped[str | None] = mapped_column(String, _fk("changes"))


class CaptureModel(Base):
    __tablename__ = "captures"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    person_id: Mapped[str] = mapped_column(String, _fk("persons"), nullable=False)
    text: Mapped[str] = mapped_column(String, nullable=False)
    captured_at: Mapped[str] = mapped_column(String, nullable=False)
    event_id: Mapped[str | None] = mapped_column(String, unique=True)
    filed_item_id: Mapped[str | None] = mapped_column(String, _fk("items"))
    dismissed_reason: Mapped[str | None] = mapped_column(String)


class NoticeEventModel(Base):
    __tablename__ = "notice_events"

    event_id: Mapped[str] = mapped_column(String, primary_key=True)
    kind: Mapped[str] = mapped_column(String, nullable=False)
    person_id: Mapped[str] = mapped_column(String, _fk("persons"), nullable=False)
    ref: Mapped[str | None] = mapped_column(String)
    received_at: Mapped[str] = mapped_column(String, nullable=False)
    reply: Mapped[str] = mapped_column(String, nullable=False)
