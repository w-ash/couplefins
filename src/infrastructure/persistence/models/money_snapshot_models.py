"""The plan model's dated figures. Money is a decimal string, as elsewhere."""

from sqlalchemy import Index, String
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.persistence.models.base import Base


class AreaSnapshotModel(Base):
    __tablename__ = "area_snapshots"
    __table_args__: tuple[Index] = (
        Index("ix_area_snapshots_as_of", "as_of", "received_at"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    push_id: Mapped[str] = mapped_column(String, nullable=False)
    as_of: Mapped[str] = mapped_column(String, nullable=False)
    received_at: Mapped[str] = mapped_column(String, nullable=False)
    area_key: Mapped[str] = mapped_column(String, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    budget: Mapped[str | None] = mapped_column(String)
    committed: Mapped[str | None] = mapped_column(String)
    forecast: Mapped[str | None] = mapped_column(String)
    spent: Mapped[str | None] = mapped_column(String)


class CostLineSnapshotModel(Base):
    __tablename__ = "cost_line_snapshots"
    __table_args__: tuple[Index] = (Index("ix_cost_line_snapshots_push", "push_id"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    push_id: Mapped[str] = mapped_column(String, nullable=False)
    as_of: Mapped[str] = mapped_column(String, nullable=False)
    received_at: Mapped[str] = mapped_column(String, nullable=False)
    line_key: Mapped[str] = mapped_column(String, nullable=False)
    area_key: Mapped[str] = mapped_column(String, nullable=False)
    item_ref: Mapped[str | None] = mapped_column(String)
    label: Mapped[str] = mapped_column(String, nullable=False)
    low: Mapped[str | None] = mapped_column(String)
    high: Mapped[str | None] = mapped_column(String)
    basis: Mapped[str | None] = mapped_column(String)
    committed: Mapped[str | None] = mapped_column(String)
    paid: Mapped[str | None] = mapped_column(String)
    forecast: Mapped[str | None] = mapped_column(String)
    payee: Mapped[str | None] = mapped_column(String)
