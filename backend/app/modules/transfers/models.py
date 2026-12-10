"""Membership transfers in and out (Database Design §3.2, BR-TRF-01..07).

OUT: REQUESTED -> BOARD_APPROVED -> LETTER_SENT -> COMPLETED (the member becomes
TRANSFERRED_OUT); IN: REQUESTED -> COMPLETED (the member becomes ACTIVE, joined by
transfer). Either may end REJECTED or CANCELLED with a reason. A member has at most one
open transfer (a generated column under a unique key).
"""

from datetime import date
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    Computed,
    Date,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.mysql import TINYINT
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import TABLE_OPTS, AuditColumnsMixin, BigPK, BigUnsigned, str_enum


class Direction(StrEnum):
    IN = "IN"
    OUT = "OUT"


class TransferStatus(StrEnum):
    REQUESTED = "REQUESTED"
    BOARD_APPROVED = "BOARD_APPROVED"
    LETTER_SENT = "LETTER_SENT"
    COMPLETED = "COMPLETED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


OPEN_STATUSES = (
    TransferStatus.REQUESTED,
    TransferStatus.BOARD_APPROVED,
    TransferStatus.LETTER_SENT,
)


class MembershipTransfer(AuditColumnsMixin, Base):
    __tablename__ = "membership_transfers"
    __table_args__ = (
        Index("ix_transfers_member", "member_id"),
        Index("ix_transfers_status", "status"),
        UniqueConstraint("member_id", "open_flag", name="uq_transfers_one_open"),
        CheckConstraint(
            "direction = 'OUT' OR status IN ('REQUESTED', 'COMPLETED', 'REJECTED', 'CANCELLED')",
            name="in_steps",
        ),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    member_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("members.id"))
    direction: Mapped[Direction] = mapped_column(str_enum(Direction))
    other_church_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("churches.id"))
    request_date: Mapped[date] = mapped_column(Date)
    reason: Mapped[str | None] = mapped_column(String(500))
    board_vote_date: Mapped[date | None] = mapped_column(Date)
    board_minute_ref: Mapped[str | None] = mapped_column(String(60))
    # OUT: our letter's number (given on approval) and the day it was sent.
    # IN: the number and date of the letter received from the other church.
    letter_no: Mapped[str | None] = mapped_column(String(40))
    letter_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[TransferStatus] = mapped_column(
        str_enum(TransferStatus), server_default=TransferStatus.REQUESTED.value
    )
    completed_date: Mapped[date | None] = mapped_column(Date)
    close_reason: Mapped[str | None] = mapped_column(String(500))
    notes: Mapped[str | None] = mapped_column(Text)
    open_flag: Mapped[int | None] = mapped_column(
        TINYINT,
        Computed(
            "IF(status IN ('REQUESTED', 'BOARD_APPROVED', 'LETTER_SENT'), 1, NULL)",
            persisted=True,
        ),
    )
