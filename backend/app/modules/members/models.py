"""Households, members and member status history (Database Design §3.2)."""

from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import Boolean, Date, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import (
    NOW,
    TABLE_OPTS,
    AuditColumnsMixin,
    BigPK,
    BigUnsigned,
    Timestamp,
    str_enum,
)


class Gender(StrEnum):
    M = "M"
    F = "F"


class MaritalStatus(StrEnum):
    SINGLE = "SINGLE"
    MARRIED = "MARRIED"
    WIDOWED = "WIDOWED"
    DIVORCED = "DIVORCED"
    SEPARATED = "SEPARATED"


class HouseholdRole(StrEnum):
    HEAD = "HEAD"
    SPOUSE = "SPOUSE"
    CHILD = "CHILD"
    RELATIVE = "RELATIVE"
    OTHER = "OTHER"


class MembershipStatus(StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    TRANSFERRED_OUT = "TRANSFERRED_OUT"
    DECEASED = "DECEASED"
    REMOVED = "REMOVED"
    NON_MEMBER = "NON_MEMBER"  # adherents, children, regular visitors


class JoinMethod(StrEnum):
    BAPTISM = "BAPTISM"
    PROFESSION_OF_FAITH = "PROFESSION_OF_FAITH"
    TRANSFER_IN = "TRANSFER_IN"
    OTHER = "OTHER"


class Household(AuditColumnsMixin, Base):
    __tablename__ = "households"
    __table_args__ = (Index("ix_households_name", "name"), TABLE_OPTS)

    id: Mapped[BigPK]
    name: Mapped[str] = mapped_column(String(150))  # "Familia ya ...", "Mr & Mrs ..."
    address: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(30))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="1")


class Member(AuditColumnsMixin, Base):
    __tablename__ = "members"
    __table_args__ = (
        UniqueConstraint("member_no", name="uq_members_member_no"),
        Index("ix_members_name", "last_name", "first_name"),
        Index("ix_members_phone", "phone"),
        Index("ix_members_status", "membership_status"),
        Index("ix_members_household", "household_id"),
        Index(
            "ft_members_names", "first_name", "middle_name", "last_name", mysql_prefix="FULLTEXT"
        ),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    member_no: Mapped[str] = mapped_column(String(20))
    first_name: Mapped[str] = mapped_column(String(60))
    middle_name: Mapped[str | None] = mapped_column(String(60))
    last_name: Mapped[str] = mapped_column(String(60))
    gender: Mapped[Gender] = mapped_column(str_enum(Gender))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    marital_status: Mapped[MaritalStatus | None] = mapped_column(str_enum(MaritalStatus))
    phone: Mapped[str | None] = mapped_column(String(30))
    alt_phone: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(150))
    residence: Mapped[str | None] = mapped_column(String(255))
    occupation: Mapped[str | None] = mapped_column(String(100))
    household_id: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("households.id"))
    household_role: Mapped[HouseholdRole | None] = mapped_column(str_enum(HouseholdRole))
    photo_attachment_id: Mapped[int | None] = mapped_column(
        BigUnsigned, ForeignKey("attachments.id")
    )
    membership_status: Mapped[MembershipStatus] = mapped_column(
        str_enum(MembershipStatus), server_default=MembershipStatus.ACTIVE.value
    )
    join_method: Mapped[JoinMethod | None] = mapped_column(str_enum(JoinMethod))
    join_date: Mapped[date | None] = mapped_column(Date)
    baptism_date: Mapped[date | None] = mapped_column(Date)
    baptism_place: Mapped[str | None] = mapped_column(String(150))
    baptized_by: Mapped[str | None] = mapped_column(String(150))
    previous_church_id: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("churches.id"))
    notes: Mapped[str | None] = mapped_column(Text)
    deleted_at: Mapped[datetime | None] = mapped_column(Timestamp)


class MemberStatusHistory(Base):
    __tablename__ = "member_status_history"
    __table_args__ = (Index("ix_msh_member", "member_id", "effective_date"), TABLE_OPTS)

    id: Mapped[BigPK]
    member_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("members.id"))
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str] = mapped_column(String(20))
    effective_date: Mapped[date] = mapped_column(Date)
    reason: Mapped[str | None] = mapped_column(String(500))
    board_minute_ref: Mapped[str | None] = mapped_column(String(60))
    changed_by: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    changed_at: Mapped[datetime] = mapped_column(Timestamp, server_default=NOW)
