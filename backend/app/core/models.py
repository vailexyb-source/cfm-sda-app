"""Cross-cutting tables: audit log and business-number sequences (Database Design §3.1)."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Index, String
from sqlalchemy.dialects.mysql import CHAR
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import (
    NOW,
    TABLE_OPTS,
    BigPK,
    BigUnsigned,
    IntUnsigned,
    SmallUnsigned,
    Timestamp,
    TinyUnsigned,
)


class AuditLog(Base):
    """Append-only. The app DB account has INSERT + SELECT only (Security §7.2)."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_entity", "entity_type", "entity_id"),
        Index("ix_audit_user_time", "user_id", "occurred_at"),
        Index("ix_audit_time", "occurred_at"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    occurred_at: Mapped[datetime] = mapped_column(Timestamp, server_default=NOW)
    user_id: Mapped[int | None] = mapped_column(BigUnsigned)
    action: Mapped[str] = mapped_column(String(40))
    entity_type: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[str | None] = mapped_column(String(40))
    before_data: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    after_data: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    user_agent: Mapped[str | None] = mapped_column(String(255))
    request_id: Mapped[str | None] = mapped_column(CHAR(36))


class NumberSequence(Base):
    """Allocated with SELECT ... FOR UPDATE inside the business transaction."""

    __tablename__ = "number_sequences"
    __table_args__ = (TABLE_OPTS,)

    code: Mapped[str] = mapped_column(String(30), primary_key=True)
    year: Mapped[int] = mapped_column(SmallUnsigned, primary_key=True, server_default="0")
    prefix: Mapped[str] = mapped_column(String(20))
    next_value: Mapped[int] = mapped_column(IntUnsigned, server_default="1")
    pad_length: Mapped[int] = mapped_column(TinyUnsigned, server_default="5")
