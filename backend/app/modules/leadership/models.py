"""Leadership terms, positions and appointments (Database Design §3.3, BR-DEP-02..08).

A term goes DRAFT -> CURRENT -> CLOSED; at most one term is CURRENT (a generated column
under a unique key). A position belongs to a department, or to the church itself
(department_id NULL: Head Elder, Treasurer, Clerk ...). An appointment puts a member in a
position for a term; a mid-term change ends it (RESIGNED or REPLACED) with a date and a
reason instead of changing it, so the history stays.
"""

from datetime import date
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.mysql import TINYINT
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import TABLE_OPTS, BigPK, BigUnsigned, CreatedAtMixin, SmallUnsigned, str_enum


class TermStatus(StrEnum):
    DRAFT = "DRAFT"
    CURRENT = "CURRENT"
    CLOSED = "CLOSED"


class AppointmentStatus(StrEnum):
    ACTIVE = "ACTIVE"
    RESIGNED = "RESIGNED"
    REPLACED = "REPLACED"
    ENDED = "ENDED"  # the term closed


class LeadershipTerm(CreatedAtMixin, Base):
    __tablename__ = "leadership_terms"
    __table_args__ = (
        UniqueConstraint("term_year", name="uq_terms_year"),
        UniqueConstraint("current_flag", name="uq_terms_one_current"),
        CheckConstraint("end_date > start_date", name="dates"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    term_year: Mapped[int] = mapped_column(SmallUnsigned)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    election_date: Mapped[date | None] = mapped_column(Date)
    board_minute_ref: Mapped[str | None] = mapped_column(String(60))
    status: Mapped[TermStatus] = mapped_column(
        str_enum(TermStatus), server_default=TermStatus.DRAFT.value
    )
    current_flag: Mapped[int | None] = mapped_column(
        TINYINT, Computed("IF(status = 'CURRENT', 1, NULL)", persisted=True)
    )


class Position(Base):
    __tablename__ = "positions"
    __table_args__ = (
        # department_id is NULL for church offices, and NULLs never collide in a unique
        # key, so the key uses dept_key (0 for church offices) instead.
        UniqueConstraint("dept_key", "code", name="uq_positions_dept_code"),
        CheckConstraint("NOT is_head OR max_holders = 1", name="head_single"),
        CheckConstraint("max_holders IS NULL OR max_holders >= 1", name="max_holders"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    department_id: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("departments.id"))
    dept_key: Mapped[int | None] = mapped_column(
        BigUnsigned, Computed("IFNULL(department_id, 0)", persisted=True)
    )
    code: Mapped[str] = mapped_column(String(40))
    title_sw: Mapped[str] = mapped_column(String(100))
    title_en: Mapped[str] = mapped_column(String(100))
    is_head: Mapped[bool] = mapped_column(Boolean, server_default="0")
    max_holders: Mapped[int | None] = mapped_column(SmallUnsigned)
    display_order: Mapped[int] = mapped_column(SmallUnsigned, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="1")


class LeaderAppointment(CreatedAtMixin, Base):
    __tablename__ = "leader_appointments"
    __table_args__ = (
        Index("ix_appt_term_position", "term_id", "position_id", "status"),
        Index("ix_appt_member", "member_id"),
        CheckConstraint("end_date IS NULL OR end_date >= start_date", name="dates"),
        CheckConstraint("(status = 'ACTIVE') = (end_date IS NULL)", name="end_date_when_ended"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    term_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("leadership_terms.id"))
    position_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("positions.id"))
    member_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("members.id"))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[AppointmentStatus] = mapped_column(
        str_enum(AppointmentStatus), server_default=AppointmentStatus.ACTIVE.value
    )
    end_reason: Mapped[str | None] = mapped_column(String(255))
    board_minute_ref: Mapped[str | None] = mapped_column(String(60))
    # The appointment this one took over from (a mid-term replacement).
    replaces_id: Mapped[int | None] = mapped_column(
        BigUnsigned, ForeignKey("leader_appointments.id")
    )
    created_by: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("users.id"))
