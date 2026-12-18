"""Income categories, fund accounts, allocation (split) rules and bank accounts.

Database Design §3.5. Workbook columns are rows here, not schema (AD-3).
"""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import (
    TABLE_OPTS,
    BigPK,
    BigUnsigned,
    CreatedAtMixin,
    Money,
    Percent,
    SmallUnsigned,
    Timestamp,
    TimestampsMixin,
    str_enum,
)


class FundType(StrEnum):
    CONFERENCE = "CONFERENCE"  # Fedha za Amana (trust funds)
    LOCAL = "LOCAL"  # Fedha za Kanisa Mahalia


class ProposalStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class BankAccountType(StrEnum):
    BANK = "BANK"
    MOBILE_MONEY = "MOBILE_MONEY"
    CASH = "CASH"


class FundAccount(Base):
    """Where money lands: the lines of the Conference and local reports."""

    __tablename__ = "fund_accounts"
    __table_args__ = (UniqueConstraint("code", name="uq_fund_accounts_code"), TABLE_OPTS)

    id: Mapped[BigPK]
    code: Mapped[str] = mapped_column(String(30))
    name_sw: Mapped[str] = mapped_column(String(100))
    name_en: Mapped[str] = mapped_column(String(100))
    fund_type: Mapped[FundType] = mapped_column(str_enum(FundType))
    department_id: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("departments.id"))
    display_order: Mapped[int] = mapped_column(SmallUnsigned, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="1")


class IncomeCategory(Base):
    """What is entered on a receipt: the columns of the receipt grid."""

    __tablename__ = "income_categories"
    __table_args__ = (UniqueConstraint("code", name="uq_income_categories_code"), TABLE_OPTS)

    id: Mapped[BigPK]
    code: Mapped[str] = mapped_column(String(30))
    name_sw: Mapped[str] = mapped_column(String(100))
    name_en: Mapped[str] = mapped_column(String(100))
    grid_group: Mapped[FundType] = mapped_column(str_enum(FundType))
    display_order: Mapped[int] = mapped_column(SmallUnsigned, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="1")


class AllocationRule(CreatedAtMixin, Base):
    """Service invariant: for a category and date, active rules sum to 100.00 and exactly
    one has receives_remainder = TRUE (BRL-02)."""

    __tablename__ = "allocation_rules"
    __table_args__ = (
        CheckConstraint("percentage > 0 AND percentage <= 100", name="percentage_range"),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from", name="effective_dates"
        ),
        Index("ix_alloc_category_dates", "income_category_id", "effective_from", "effective_to"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    income_category_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("income_categories.id"))
    fund_account_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("fund_accounts.id"))
    percentage: Mapped[Decimal] = mapped_column(Percent)
    receives_remainder: Mapped[bool] = mapped_column(Boolean, server_default="0")
    effective_from: Mapped[date] = mapped_column(Date)
    effective_to: Mapped[date | None] = mapped_column(Date)
    created_by: Mapped[int | None] = mapped_column(BigUnsigned)


class AllocationRuleProposal(CreatedAtMixin, Base):
    """A new split for one income category from a date, proposed by the treasurer and
    approved by someone else (Security §4.2: Pastor co-approval). Approval closes the
    category's current rules the day before and inserts the proposed ones."""

    __tablename__ = "allocation_rule_proposals"
    __table_args__ = (
        CheckConstraint("decided_by IS NULL OR decided_by <> proposed_by", name="maker_checker"),
        Index("ix_alloc_proposals_category", "income_category_id", "status"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    # Explicit names: the conventional ones exceed MariaDB's 64 characters.
    income_category_id: Mapped[int] = mapped_column(
        BigUnsigned, ForeignKey("income_categories.id", name="fk_alloc_proposals_category")
    )
    effective_from: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(String(500))
    status: Mapped[ProposalStatus] = mapped_column(
        str_enum(ProposalStatus), server_default=ProposalStatus.PENDING.value
    )
    proposed_by: Mapped[int] = mapped_column(
        BigUnsigned, ForeignKey("users.id", name="fk_alloc_proposals_proposed_by")
    )
    decided_by: Mapped[int | None] = mapped_column(
        BigUnsigned, ForeignKey("users.id", name="fk_alloc_proposals_decided_by")
    )
    decided_at: Mapped[datetime | None] = mapped_column(Timestamp)
    decision_note: Mapped[str | None] = mapped_column(String(500))


class AllocationRuleProposalLine(Base):
    __tablename__ = "allocation_rule_proposal_lines"
    __table_args__ = (
        UniqueConstraint("proposal_id", "fund_account_id", name="uq_alloc_proposal_lines_fund"),
        CheckConstraint("percentage > 0 AND percentage <= 100", name="percentage_range"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    proposal_id: Mapped[int] = mapped_column(
        BigUnsigned,
        ForeignKey("allocation_rule_proposals.id", name="fk_alloc_proposal_lines_proposal"),
    )
    fund_account_id: Mapped[int] = mapped_column(
        BigUnsigned, ForeignKey("fund_accounts.id", name="fk_alloc_proposal_lines_fund")
    )
    percentage: Mapped[Decimal] = mapped_column(Percent)
    receives_remainder: Mapped[bool] = mapped_column(Boolean, server_default="0")


class BankAccount(Base):
    __tablename__ = "bank_accounts"
    __table_args__ = (TABLE_OPTS,)

    id: Mapped[BigPK]
    name: Mapped[str] = mapped_column(String(100))
    institution: Mapped[str] = mapped_column(String(100))  # CRDB, NMB, M-Pesa ...
    account_type: Mapped[BankAccountType] = mapped_column(str_enum(BankAccountType))
    account_no_last4: Mapped[str | None] = mapped_column(String(4))  # full number never stored
    fund_type: Mapped[FundType] = mapped_column(str_enum(FundType))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="1")


class OpeningBalance(TimestampsMixin, Base):
    """What each fund held at go-live (G10): the end of one day, the same for every fund.

    A local fund's money in hand; for a Conference fund, what was still owed to the
    Conference. From then on a balance is this plus what happened after the day: before
    it the workbook is the record. Changed only while the month after the day is open.
    """

    __tablename__ = "opening_balances"
    __table_args__ = (
        UniqueConstraint("fund_account_id", name="uq_opening_balances_fund"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    fund_account_id: Mapped[int] = mapped_column(
        BigUnsigned, ForeignKey("fund_accounts.id", name="fk_opening_balances_fund")
    )
    as_of_date: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Money)
    updated_by: Mapped[int] = mapped_column(
        BigUnsigned, ForeignKey("users.id", name="fk_opening_balances_updated_by")
    )
