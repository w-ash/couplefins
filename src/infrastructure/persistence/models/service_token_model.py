from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.persistence.models.base import Base


class ServiceTokenModel(Base):
    """A service token. Only the secret's SHA-256 and last four characters are kept.
    ``scopes`` is a space-separated list."""

    __tablename__ = "service_tokens"
    __table_args__: tuple[CheckConstraint | Index, ...] = (
        CheckConstraint(
            "char_length(token_hash) = 64", name="ck_service_tokens_hash_length"
        ),
        CheckConstraint(
            "char_length(last_four) = 4", name="ck_service_tokens_last_four"
        ),
        CheckConstraint("scopes <> ''", name="ck_service_tokens_scopes"),
        CheckConstraint(
            "role NOT IN ('agent-read', 'agent-write') OR for_person_id IS NOT NULL",
            name="ck_service_tokens_agent_person",
        ),
        # A name is unique among tokens that are neither revoked nor rotated away.
        Index(
            "uq_service_tokens_current_name",
            "name",
            unique=True,
            postgresql_where=text("revoked_at IS NULL AND overlap_ends_at IS NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    role: Mapped[str] = mapped_column(String, nullable=False)
    scopes: Mapped[str] = mapped_column(String, nullable=False)
    for_person_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("persons.id"), nullable=True
    )
    token_hash: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    last_four: Mapped[str] = mapped_column(String, nullable=False)
    note: Mapped[str] = mapped_column(String, nullable=False, server_default="")
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    created_by_person_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("persons.id"), nullable=True
    )
    expires_at: Mapped[str] = mapped_column(String, nullable=False)
    last_used_at: Mapped[str | None] = mapped_column(String, nullable=True)
    last_used_route: Mapped[str | None] = mapped_column(String, nullable=True)
    rotated_from_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("service_tokens.id"), nullable=True
    )
    overlap_ends_at: Mapped[str | None] = mapped_column(String, nullable=True)
    revoked_at: Mapped[str | None] = mapped_column(String, nullable=True)
    revoked_by_person_id: Mapped[str | None] = mapped_column(
        String, ForeignKey("persons.id"), nullable=True
    )
    failed_uses: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="0"
    )
    last_failed_at: Mapped[str | None] = mapped_column(String, nullable=True)
    last_failed_reason: Mapped[str | None] = mapped_column(String, nullable=True)
