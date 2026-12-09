"""Remittances and bank balances (Phase 2, step 14): conference_remittances,
remittance_lines and bank_balance_snapshots (Database Design §3.7).

Beyond the design, as for deposits: a remittance has notes and is voided with a reason
(void_reason, voided_by, voided_at). A balance recorded again for the same account and
day replaces the first (the audit log keeps the old value). The app account may read,
add and update all three, never delete.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op
from app.core.db_privileges import NO_DELETE, grant, revoke_all

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "bank_balance_snapshots",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("bank_account_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("as_of_date", sa.Date(), nullable=False),
        sa.Column("balance", mysql.DECIMAL(precision=14, scale=2), nullable=False),
        sa.Column("statement_ref", sa.String(length=60), nullable=True),
        sa.Column("created_by", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["bank_account_id"],
            ["bank_accounts.id"],
            name=op.f("fk_bank_balance_snapshots_bank_account_id_bank_accounts"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_bank_balance_snapshots_created_by_users")
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("bank_account_id", "as_of_date", name="uq_balance_snap"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "conference_remittances",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("period_year", mysql.SMALLINT(unsigned=True), nullable=False),
        sa.Column("period_month", mysql.TINYINT(unsigned=True), nullable=False),
        sa.Column("remittance_date", sa.Date(), nullable=False),
        sa.Column("reference", sa.String(length=60), nullable=True),
        sa.Column("bank_account_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("total_amount", mysql.DECIMAL(precision=14, scale=2), nullable=False),
        sa.Column(
            "status",
            sa.Enum("ACTIVE", "VOID", name="recordstatus"),
            server_default="ACTIVE",
            nullable=False,
        ),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("void_reason", sa.String(length=500), nullable=True),
        sa.Column("voided_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("voided_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("created_by", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "period_month BETWEEN 1 AND 12", name=op.f("ck_conference_remittances_month_valid")
        ),
        sa.CheckConstraint(
            "total_amount > 0", name=op.f("ck_conference_remittances_total_positive")
        ),
        sa.ForeignKeyConstraint(
            ["bank_account_id"],
            ["bank_accounts.id"],
            name=op.f("fk_conference_remittances_bank_account_id_bank_accounts"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_conference_remittances_created_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["voided_by"], ["users.id"], name=op.f("fk_conference_remittances_voided_by_users")
        ),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ix_remit_period", "conference_remittances", ["period_year", "period_month"], unique=False
    )
    op.create_table(
        "remittance_lines",
        sa.Column("remittance_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("fund_account_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("amount", mysql.DECIMAL(precision=14, scale=2), nullable=False),
        sa.CheckConstraint("amount > 0", name=op.f("ck_remittance_lines_amount_positive")),
        sa.ForeignKeyConstraint(
            ["fund_account_id"],
            ["fund_accounts.id"],
            name=op.f("fk_remittance_lines_fund_account_id_fund_accounts"),
        ),
        sa.ForeignKeyConstraint(
            ["remittance_id"],
            ["conference_remittances.id"],
            name=op.f("fk_remittance_lines_remittance_id_conference_remittances"),
        ),
        sa.PrimaryKeyConstraint("remittance_id", "fund_account_id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    grant(NO_DELETE, "conference_remittances", "remittance_lines", "bank_balance_snapshots")


def downgrade() -> None:
    revoke_all("bank_balance_snapshots", "remittance_lines", "conference_remittances")
    # Dropping a table drops its indexes (some are needed by foreign keys until then).
    op.drop_table("remittance_lines")
    op.drop_table("conference_remittances")
    op.drop_table("bank_balance_snapshots")
