"""Payment vouchers (Phase 2, step 13): payment_vouchers (Database Design §3.8), the
Hati ya Malipo. A voucher pays a department's spending from one active local fund, either
on its own or to disburse an approved fund request.

Beyond the design: posted_by records who posted it, and the index on fund_request_id is not
unique (a voided voucher may be followed by another; the service allows one live voucher
per request). The app account may read, add and update, never delete. Voucher numbers come
from number_sequences rows (PAYMENT_VOUCHER, one per year) created on first use.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op
from app.core.db_privileges import NO_DELETE, grant, revoke_all

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "payment_vouchers",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("pv_no", sa.String(length=30), nullable=False),
        sa.Column("pv_date", sa.Date(), nullable=False),
        sa.Column("department_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("fund_account_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("fund_request_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("payee", sa.String(length=150), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("amount", mysql.DECIMAL(precision=14, scale=2), nullable=False),
        sa.Column(
            "payment_method",
            sa.Enum("CASH", "MOBILE_MONEY", "BANK_TRANSFER", "CHEQUE", name="paymentmethod"),
            nullable=False,
        ),
        sa.Column("payment_ref", sa.String(length=60), nullable=True),
        sa.Column("bank_account_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column(
            "status",
            sa.Enum("DRAFT", "APPROVED", "POSTED", "VOID", name="voucherstatus"),
            server_default="DRAFT",
            nullable=False,
        ),
        sa.Column("prepared_by", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("approved_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("approved_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("posted_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("posted_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("void_reason", sa.String(length=500), nullable=True),
        sa.Column("voided_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("voided_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column(
            "updated_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.CheckConstraint("amount > 0", name=op.f("ck_payment_vouchers_amount_positive")),
        sa.CheckConstraint(
            "approved_by IS NULL OR approved_by <> prepared_by",
            name=op.f("ck_payment_vouchers_maker_checker"),
        ),
        sa.ForeignKeyConstraint(
            ["approved_by"], ["users.id"], name=op.f("fk_payment_vouchers_approved_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["bank_account_id"],
            ["bank_accounts.id"],
            name=op.f("fk_payment_vouchers_bank_account_id_bank_accounts"),
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name=op.f("fk_payment_vouchers_department_id_departments"),
        ),
        sa.ForeignKeyConstraint(
            ["fund_account_id"],
            ["fund_accounts.id"],
            name=op.f("fk_payment_vouchers_fund_account_id_fund_accounts"),
        ),
        sa.ForeignKeyConstraint(
            ["fund_request_id"],
            ["fund_requests.id"],
            name=op.f("fk_payment_vouchers_fund_request_id_fund_requests"),
        ),
        sa.ForeignKeyConstraint(
            ["posted_by"], ["users.id"], name=op.f("fk_payment_vouchers_posted_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["prepared_by"], ["users.id"], name=op.f("fk_payment_vouchers_prepared_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["voided_by"], ["users.id"], name=op.f("fk_payment_vouchers_voided_by_users")
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("pv_no", name="uq_pv_no"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_pv_date", "payment_vouchers", ["pv_date"], unique=False)
    op.create_index(
        "ix_pv_dept_date", "payment_vouchers", ["department_id", "pv_date"], unique=False
    )
    op.create_index("ix_pv_fund_request", "payment_vouchers", ["fund_request_id"], unique=False)
    grant(NO_DELETE, "payment_vouchers")


def downgrade() -> None:
    revoke_all("payment_vouchers")
    # Dropping a table drops its indexes (some are needed by foreign keys until then).
    op.drop_table("payment_vouchers")
