"""Uploaded files, stored outside the web root under a random key (Security §5)."""

from datetime import datetime

from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.dialects.mysql import CHAR
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import NOW, TABLE_OPTS, BigPK, BigUnsigned, IntUnsigned, Timestamp


class Attachment(Base):
    __tablename__ = "attachments"
    __table_args__ = (Index("ix_attachments_entity", "entity_type", "entity_id"), TABLE_OPTS)

    id: Mapped[BigPK]
    entity_type: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[int] = mapped_column(BigUnsigned)
    file_name: Mapped[str] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(IntUnsigned)
    sha256: Mapped[str] = mapped_column(CHAR(64))
    uploaded_by: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    uploaded_at: Mapped[datetime] = mapped_column(Timestamp, server_default=NOW)
