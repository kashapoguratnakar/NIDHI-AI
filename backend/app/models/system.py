"""Phase 2 foundation database model for verifying migrations and platform state."""

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin


class SystemBootstrap(TimestampMixin, Base):
    """Stores platform initialization metadata and schema verification state."""

    __tablename__ = "system_bootstrap"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    component: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    phase: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ready")
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
