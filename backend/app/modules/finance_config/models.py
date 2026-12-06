"""Income categories, fund accounts, allocation (split) rules and bank accounts.

Database Design §3.5. Workbook columns are rows here, not schema (AD-3).
"""

from datetime import date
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
    Percent,
    SmallUnsigned,
    str_enum,
)


class FundType(StrEnum):
    CONFERENCE = "CONFERENCE"  # Fedha za Amana (trust funds)
    LOCAL = "LOCAL"  # Fedha za Kanisa Mahalia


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
