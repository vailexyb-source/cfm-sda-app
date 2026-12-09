"""Annual budgets and their lines (Database Design §3.9, BR-BUD-01..05).

A fiscal year's budget goes DRAFT -> APPROVED (with the board minute). An approved budget
changes only through a revision: a new DRAFT with the next revision number, which on
approval makes the old one SUPERSEDED. At most one budget of a year is APPROVED (a
generated column under a unique key).
"""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import CheckConstraint, Computed, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.mysql import TINYINT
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
    str_enum,
)


class BudgetStatus(StrEnum):
    DRAFT = "DRAFT"
    APPROVED = "APPROVED"
    SUPERSEDED = "SUPERSEDED"


class LineType(StrEnum):
    INCOME = "INCOME"
    EXPENSE = "EXPENSE"


class Budget(CreatedAtMixin, Base):
    __tablename__ = "budgets"
    __table_args__ = (
        UniqueConstraint("fiscal_year", "revision_no", name="uq_budget_rev"),
        UniqueConstraint("fiscal_year", "approved_flag", name="uq_budget_one_approved"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    fiscal_year: Mapped[int] = mapped_column(SmallUnsigned)
    revision_no: Mapped[int] = mapped_column(SmallUnsigned, server_default="0")
    status: Mapped[BudgetStatus] = mapped_column(
        str_enum(BudgetStatus), server_default=BudgetStatus.DRAFT.value
    )
    board_minute_ref: Mapped[str | None] = mapped_column(String(60))
    approved_by: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(Timestamp)
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    approved_flag: Mapped[int | None] = mapped_column(
        TINYINT, Computed("IF(status = 'APPROVED', 1, NULL)", persisted=True)
    )


class BudgetLine(Base):
    """INCOME lines name a fund (or only a label); EXPENSE lines a department."""

    __tablename__ = "budget_lines"
    __table_args__ = (
        UniqueConstraint("budget_id", "fund_account_id", name="uq_budget_line_fund"),
        UniqueConstraint("budget_id", "department_id", name="uq_budget_line_dept"),
        CheckConstraint("amount >= 0", name="amount_not_negative"),
        CheckConstraint(
            "(line_type = 'INCOME' AND department_id IS NULL) OR (line_type = 'EXPENSE'"
            " AND department_id IS NOT NULL AND fund_account_id IS NULL)",
            name="target",
        ),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    budget_id: Mapped[int] = mapped_column(
        BigUnsigned, ForeignKey("budgets.id", ondelete="CASCADE")
    )
    line_type: Mapped[LineType] = mapped_column(str_enum(LineType))
    fund_account_id: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("fund_accounts.id"))
    department_id: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("departments.id"))
    label: Mapped[str | None] = mapped_column(String(100))
    amount: Mapped[Decimal] = mapped_column(Money)
    formula: Mapped[str | None] = mapped_column(String(100))
