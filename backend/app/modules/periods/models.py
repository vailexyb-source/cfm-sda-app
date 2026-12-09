"""Month close (Database Design §3.9, BR-PRD-01, BR-PRD-02).

A month without a row is open. Closing adds or updates the row; reopening keeps who closed
it and records who reopened it and why, so the history of a period stays on the row and in
the audit log.
"""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import TABLE_OPTS, BigUnsigned, SmallUnsigned, Timestamp, TinyUnsigned, str_enum


class PeriodStatus(StrEnum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"


class FiscalPeriod(Base):
    __tablename__ = "fiscal_periods"
    __table_args__ = (CheckConstraint("month BETWEEN 1 AND 12", name="month_range"), TABLE_OPTS)

    year: Mapped[int] = mapped_column(SmallUnsigned, primary_key=True, autoincrement=False)
    month: Mapped[int] = mapped_column(TinyUnsigned, primary_key=True, autoincrement=False)
    status: Mapped[PeriodStatus] = mapped_column(
        str_enum(PeriodStatus), server_default=PeriodStatus.OPEN.value
    )
    closed_by: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    closed_at: Mapped[datetime | None] = mapped_column(Timestamp)
    reopened_by: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    reopened_at: Mapped[datetime | None] = mapped_column(Timestamp)
    reopen_reason: Mapped[str | None] = mapped_column(String(500))
