from sqlalchemy import BigInteger, Identity, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.persistence.models.base import Base


class PersonModel(Base):
    __tablename__ = "persons"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    adjustment_account: Mapped[str] = mapped_column(
        String, nullable=False, server_default=""
    )
    password_hash: Mapped[str] = mapped_column(
        String, nullable=False, server_default=""
    )
    theme_preference: Mapped[str] = mapped_column(
        String, nullable=False, server_default="system"
    )
    chat_voice: Mapped[str] = mapped_column(
        String, nullable=False, server_default="fiona"
    )
    apple_sub: Mapped[str | None] = mapped_column(String, nullable=True, unique=True)
    session_version: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="0"
    )
    # The order every read lists the people in: the order the pages showed when the
    # column came, then each new person after.
    created_order: Mapped[int] = mapped_column(
        BigInteger, Identity(always=False), nullable=False
    )
