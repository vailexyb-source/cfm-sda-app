"""Bank deposits and the batches they cover, Conference remittances and recorded bank
balances (Database Design §3.7)."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import (
    TABLE_OPTS,
    BigPK,
    BigUnsigned,
    CreatedAtMixin,
    Money,
    SmallUnsigned,
    Timestamp,
    TinyUnsigned,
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


class ConferenceRemittance(CreatedAtMixin, Base):
    """Trust money sent to the Conference for one month (BR-BNK-04), one line per fund."""

    __tablename__ = "conference_remittances"
    __table_args__ = (
        Index("ix_remit_period", "period_year", "period_month"),
        CheckConstraint("period_month BETWEEN 1 AND 12", name="month_valid"),
        CheckConstraint("total_amount > 0", name="total_positive"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    period_year: Mapped[int] = mapped_column(SmallUnsigned)
    period_month: Mapped[int] = mapped_column(TinyUnsigned)
    remittance_date: Mapped[date] = mapped_column(Date)
    reference: Mapped[str | None] = mapped_column(String(60))
    bank_account_id: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("bank_accounts.id"))
    total_amount: Mapped[Decimal] = mapped_column(Money)
    status: Mapped[RecordStatus] = mapped_column(
        str_enum(RecordStatus), server_default=RecordStatus.ACTIVE.value
    )
    notes: Mapped[str | None] = mapped_column(String(500))
    # Beyond the design, as for deposits: a wrong remittance is voided with a reason.
    void_reason: Mapped[str | None] = mapped_column(String(500))
    voided_by: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    voided_at: Mapped[datetime | None] = mapped_column(Timestamp)
    created_by: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("users.id"))


class RemittanceLine(Base):
    """The amount of one Conference fund in a remittance (the fund type is service-checked)."""

    __tablename__ = "remittance_lines"
    __table_args__ = (CheckConstraint("amount > 0", name="amount_positive"), TABLE_OPTS)

    remittance_id: Mapped[int] = mapped_column(
        BigUnsigned, ForeignKey("conference_remittances.id"), primary_key=True
    )
    fund_account_id: Mapped[int] = mapped_column(
        BigUnsigned, ForeignKey("fund_accounts.id"), primary_key=True
    )
    amount: Mapped[Decimal] = mapped_column(Money)


class BankBalanceSnapshot(CreatedAtMixin, Base):
    """Salio Halisi Benki: an account's balance on a date, from its statement (BR-BNK-05).

    One per account and date; recording it again replaces it (the audit log keeps the old).
    """

    __tablename__ = "bank_balance_snapshots"
    __table_args__ = (
        UniqueConstraint("bank_account_id", "as_of_date", name="uq_balance_snap"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    bank_account_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("bank_accounts.id"))
    as_of_date: Mapped[date] = mapped_column(Date)
    balance: Mapped[Decimal] = mapped_column(Money)
    statement_ref: Mapped[str | None] = mapped_column(String(60))
    created_by: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("users.id"))
