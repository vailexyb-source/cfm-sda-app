"""Bank deposits and the batches they cover (Database Design §3.7).

Conference remittances and bank balance snapshots come in Phase 2.
"""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import (
    TABLE_OPTS,
    BigPK,
    BigUnsigned,
    CreatedAtMixin,
    Money,
    Timestamp,
    str_enum,
)
from app.modules.finance_config.models import FundType
from app.modules.receipts.models import RecordStatus


class BankDeposit(CreatedAtMixin, Base):
    __tablename__ = "bank_deposits"
    __table_args__ = (
        Index("ix_deposits_date", "deposit_date"),
        CheckConstraint("amount > 0", name="amount_positive"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    bank_account_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("bank_accounts.id"))
    fund_type: Mapped[FundType] = mapped_column(str_enum(FundType))
    deposit_date: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Money)
    slip_no: Mapped[str | None] = mapped_column(String(60))
    deposited_by: Mapped[str | None] = mapped_column(String(150))
    status: Mapped[RecordStatus] = mapped_column(
        str_enum(RecordStatus), server_default=RecordStatus.ACTIVE.value
    )
    notes: Mapped[str | None] = mapped_column(String(500))
    # A wrong deposit is voided with a reason, never edited or deleted (migration 0008).
    void_reason: Mapped[str | None] = mapped_column(String(500))
    voided_by: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    voided_at: Mapped[datetime | None] = mapped_column(Timestamp)
    created_by: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("users.id"))


class DepositBatch(Base):
    """Which batches a deposit covers (many-to-many, partial amounts allowed)."""

    __tablename__ = "deposit_batches"
    __table_args__ = (CheckConstraint("amount > 0", name="amount_positive"), TABLE_OPTS)

    deposit_id: Mapped[int] = mapped_column(
        BigUnsigned, ForeignKey("bank_deposits.id"), primary_key=True
    )
    batch_id: Mapped[int] = mapped_column(
        BigUnsigned, ForeignKey("collection_batches.id"), primary_key=True
    )
    amount: Mapped[Decimal] = mapped_column(Money)
