"""Collection batches, receipts, receipt lines and stored allocations (Database Design §3.6)."""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import (
    TABLE_OPTS,
    BigPK,
    BigUnsigned,
    Money,
    SmallUnsigned,
    Timestamp,
    TimestampsMixin,
    str_enum,
)


class BatchType(StrEnum):
    SABBATH = "SABBATH"
    MIDWEEK = "MIDWEEK"
    SPECIAL = "SPECIAL"
    IMPORT = "IMPORT"


class BatchStatus(StrEnum):
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    VERIFIED = "VERIFIED"
    POSTED = "POSTED"
    REJECTED = "REJECTED"


class GiverType(StrEnum):
    MEMBER = "MEMBER"
    HOUSEHOLD = "HOUSEHOLD"
    VISITOR = "VISITOR"
    ANONYMOUS = "ANONYMOUS"  # e.g. "SHEMASI MKUU" loose plate offerings


class PaymentMethod(StrEnum):
    CASH = "CASH"
    MOBILE_MONEY = "MOBILE_MONEY"
    BANK_TRANSFER = "BANK_TRANSFER"
    CHEQUE = "CHEQUE"


class RecordStatus(StrEnum):
    ACTIVE = "ACTIVE"
    VOID = "VOID"


class CollectionBatch(TimestampsMixin, Base):
    __tablename__ = "collection_batches"
    __table_args__ = (
        Index("ix_batches_week", "week_ending_date"),
        Index("ix_batches_status", "status"),
        CheckConstraint("verified_by IS NULL OR verified_by <> prepared_by", name="maker_checker"),
        CheckConstraint("cash_counted IS NULL OR cash_counted >= 0", name="cash_counted"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    week_ending_date: Mapped[date] = mapped_column(Date)  # Sabbath ("Wiki inayoishia tarehe")
    batch_type: Mapped[BatchType] = mapped_column(
        str_enum(BatchType), server_default=BatchType.SABBATH.value
    )
    description: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[BatchStatus] = mapped_column(
        str_enum(BatchStatus), server_default=BatchStatus.DRAFT.value
    )
    cash_counted: Mapped[Decimal | None] = mapped_column(Money)  # physical count (BR-RCP-09)
    count_details: Mapped[dict[str, Any] | None] = mapped_column(JSON)  # denominations
    prepared_by: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    submitted_at: Mapped[datetime | None] = mapped_column(Timestamp)
    verified_by: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    verified_at: Mapped[datetime | None] = mapped_column(Timestamp)
    posted_by: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    posted_at: Mapped[datetime | None] = mapped_column(Timestamp)
    rejection_reason: Mapped[str | None] = mapped_column(String(500))


class Receipt(TimestampsMixin, Base):
    __tablename__ = "receipts"
    __table_args__ = (
        UniqueConstraint("receipt_no", name="uq_receipts_receipt_no"),
        Index("ix_receipts_batch", "batch_id", "line_no"),
        Index("ix_receipts_member", "member_id"),
        Index("ix_receipts_household", "household_id"),
        CheckConstraint(
            "(giver_type = 'MEMBER' AND member_id IS NOT NULL)"
            " OR (giver_type = 'HOUSEHOLD' AND household_id IS NOT NULL)"
            " OR (giver_type IN ('VISITOR', 'ANONYMOUS'))",
            name="giver",
        ),
        CheckConstraint("total_amount = conference_total + local_total", name="totals"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    batch_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("collection_batches.id"))
    receipt_no: Mapped[str] = mapped_column(String(30))
    line_no: Mapped[int] = mapped_column(SmallUnsigned)  # S/NO within the batch
    giver_type: Mapped[GiverType] = mapped_column(str_enum(GiverType))
    member_id: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("members.id"))
    household_id: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("households.id"))
    giver_name: Mapped[str] = mapped_column(String(150))  # snapshot / free text
    payment_method: Mapped[PaymentMethod] = mapped_column(
        str_enum(PaymentMethod), server_default=PaymentMethod.CASH.value
    )
    payment_ref: Mapped[str | None] = mapped_column(String(60))
    # Cached totals, maintained by the service in the same transaction as the lines.
    total_amount: Mapped[Decimal] = mapped_column(Money, server_default="0")
    conference_total: Mapped[Decimal] = mapped_column(Money, server_default="0")
    local_total: Mapped[Decimal] = mapped_column(Money, server_default="0")
    status: Mapped[RecordStatus] = mapped_column(
        str_enum(RecordStatus), server_default=RecordStatus.ACTIVE.value
    )
    void_reason: Mapped[str | None] = mapped_column(String(500))
    voided_by: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    voided_at: Mapped[datetime | None] = mapped_column(Timestamp)
    created_by: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    updated_by: Mapped[int | None] = mapped_column(BigUnsigned)


class ReceiptLine(Base):
    __tablename__ = "receipt_lines"
    __table_args__ = (
        UniqueConstraint("receipt_id", "income_category_id", name="uq_receipt_lines"),
        CheckConstraint("amount > 0", name="amount_positive"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    # Lines may be deleted only while the batch is DRAFT (service-enforced).
    receipt_id: Mapped[int] = mapped_column(
        BigUnsigned, ForeignKey("receipts.id", ondelete="CASCADE")
    )
    income_category_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("income_categories.id"))
    amount: Mapped[Decimal] = mapped_column(Money)


class ReceiptAllocation(Base):
    """The split of one receipt line, computed once when saved (AD-4)."""

    __tablename__ = "receipt_allocations"
    __table_args__ = (
        UniqueConstraint("receipt_line_id", "fund_account_id", name="uq_receipt_alloc"),
        Index("ix_receipt_alloc_fund", "fund_account_id"),
        CheckConstraint("amount >= 0", name="amount_non_negative"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    receipt_line_id: Mapped[int] = mapped_column(
        BigUnsigned, ForeignKey("receipt_lines.id", ondelete="CASCADE")
    )
    fund_account_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("fund_accounts.id"))
    allocation_rule_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("allocation_rules.id"))
    amount: Mapped[Decimal] = mapped_column(Money)
