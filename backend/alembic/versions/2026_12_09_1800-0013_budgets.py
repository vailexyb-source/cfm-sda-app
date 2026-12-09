"""Budgets (Phase 2, step 15): budgets and budget_lines (Database Design §3.9).

At most one approved budget a year (generated approved_flag under a unique key). The app
account may read, add and update budgets, never delete; a draft's lines are replaced
whole on each save, so budget_lines also allows delete (only drafts are changed, which
the service checks).

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op
from app.core.db_privileges import FULL_DML, NO_DELETE, grant, revoke_all

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "budgets",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("fiscal_year", mysql.SMALLINT(unsigned=True), nullable=False),
        sa.Column("revision_no", mysql.SMALLINT(unsigned=True), server_default="0", nullable=False),
        sa.Column(
            "status",
            sa.Enum("DRAFT", "APPROVED", "SUPERSEDED", name="budgetstatus"),
            server_default="DRAFT",
            nullable=False,
        ),
        sa.Column("board_minute_ref", sa.String(length=60), nullable=True),
        sa.Column("approved_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("approved_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column(
            "approved_flag",
            mysql.TINYINT(),
            sa.Computed("IF(status = 'APPROVED', 1, NULL)", persisted=True),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["approved_by"], ["users.id"], name=op.f("fk_budgets_approved_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_budgets_created_by_users")
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("fiscal_year", "approved_flag", name="uq_budget_one_approved"),
        sa.UniqueConstraint("fiscal_year", "revision_no", name="uq_budget_rev"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "budget_lines",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("budget_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("line_type", sa.Enum("INCOME", "EXPENSE", name="linetype"), nullable=False),
        sa.Column("fund_account_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("department_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("label", sa.String(length=100), nullable=True),
        sa.Column("amount", mysql.DECIMAL(precision=14, scale=2), nullable=False),
        sa.Column("formula", sa.String(length=100), nullable=True),
        sa.CheckConstraint(
            "(line_type = 'INCOME' AND department_id IS NULL) OR (line_type = 'EXPENSE' AND department_id IS NOT NULL AND fund_account_id IS NULL)",
            name=op.f("ck_budget_lines_target"),
        ),
        sa.CheckConstraint("amount >= 0", name=op.f("ck_budget_lines_amount_not_negative")),
        sa.ForeignKeyConstraint(
            ["budget_id"],
            ["budgets.id"],
            name=op.f("fk_budget_lines_budget_id_budgets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name=op.f("fk_budget_lines_department_id_departments"),
        ),
        sa.ForeignKeyConstraint(
            ["fund_account_id"],
            ["fund_accounts.id"],
            name=op.f("fk_budget_lines_fund_account_id_fund_accounts"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("budget_id", "department_id", name="uq_budget_line_dept"),
        sa.UniqueConstraint("budget_id", "fund_account_id", name="uq_budget_line_fund"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    grant(NO_DELETE, "budgets")
    # A draft's lines are replaced when it is saved.
    grant(FULL_DML, "budget_lines")


def downgrade() -> None:
    revoke_all("budget_lines", "budgets")
    op.drop_table("budget_lines")
    op.drop_table("budgets")
