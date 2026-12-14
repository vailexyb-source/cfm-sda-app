"""Baptism events and the people baptized at them (Database Design §3.2, BR-BAP-01..05).

An event is a baptism that took place: its date, place and officiating pastor. Each
person baptized has one record, linking the event to their member record, with the
certificate number. A member has at most one baptism record here.
"""

from datetime import date

from sqlalchemy import Date, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import TABLE_OPTS, AuditColumnsMixin, BigPK, BigUnsigned


class BaptismEvent(AuditColumnsMixin, Base):
    __tablename__ = "baptism_events"
    __table_args__ = (Index("ix_baptism_events_date", "event_date"), TABLE_OPTS)

    id: Mapped[BigPK]
    event_date: Mapped[date] = mapped_column(Date)
    location: Mapped[str] = mapped_column(String(150))
    officiating_pastor: Mapped[str] = mapped_column(String(150))
    notes: Mapped[str | None] = mapped_column(Text)


class BaptismRecord(AuditColumnsMixin, Base):
    __tablename__ = "baptism_records"
    __table_args__ = (
        UniqueConstraint("member_id", name="uq_baptism_records_member"),
        UniqueConstraint("certificate_no", name="uq_baptism_records_cert"),
        Index("ix_baptism_records_event", "baptism_event_id"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    baptism_event_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("baptism_events.id"))
    member_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("members.id"))
    certificate_no: Mapped[str] = mapped_column(String(30))
