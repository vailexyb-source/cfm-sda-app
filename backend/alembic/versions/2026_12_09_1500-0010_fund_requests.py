"""Fund requests (Phase 2, step 12): fund_requests and fund_request_actions (Database
Design §3.8), the paper Fomu ya Maombi ya Fedha with one action row per signed step.

The app account may read, add and update both, never delete. Request numbers come from
number_sequences rows (FUND_REQUEST, one per year) created on first use.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op
from app.core.db_privileges import NO_DELETE, grant, revoke_all

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "fund_requests",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("request_no", sa.String(length=30), nullable=False),
        sa.Column("request_date", sa.Date(), nullable=False),
        sa.Column("department_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("requester_user_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("requester_name", sa.String(length=150), nullable=False),
        sa.Column("amount_requested", mysql.DECIMAL(precision=14, scale=2), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("needed_by", sa.Date(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "SUBMITTED",
                "DEPT_APPROVED",
                "FUNDS_CONFIRMED",
                "FUNDS_UNAVAILABLE",
                "APPROVED",
                "REJECTED",
                "DISBURSED",
                "RECEIVED",
                "RETIRED",
                "CANCELLED",
                name="requeststatus",
            ),
            server_default="SUBMITTED",
            nullable=False,
        ),
        sa.Column("funds_available", sa.Boolean(), nullable=True),
        sa.Column("amount_approved", mysql.DECIMAL(precision=14, scale=2), nullable=True),
        sa.Column("amount_disbursed", mysql.DECIMAL(precision=14, scale=2), nullable=True),
        sa.Column("amount_received", mysql.DECIMAL(precision=14, scale=2), nullable=True),
        sa.Column("amount_spent", mysql.DECIMAL(precision=14, scale=2), nullable=True),
        sa.Column("amount_returned", mysql.DECIMAL(precision=14, scale=2), nullable=True),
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
        sa.CheckConstraint(
            "amount_approved IS NULL OR amount_approved >= 0",
            name=op.f("ck_fund_requests_amount_approved_range"),
        ),
        sa.CheckConstraint(
            "amount_disbursed IS NULL OR amount_disbursed <= amount_approved",
            name=op.f("ck_fund_requests_disbursed_within_approved"),
        ),
        sa.CheckConstraint(
            "amount_requested > 0", name=op.f("ck_fund_requests_amount_requested_positive")
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name=op.f("fk_fund_requests_department_id_departments"),
        ),
        sa.ForeignKeyConstraint(
            ["requester_user_id"],
            ["users.id"],
            name=op.f("fk_fund_requests_requester_user_id_users"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("request_no", name="uq_fund_requests_no"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ix_fund_requests_dept", "fund_requests", ["department_id", "request_date"], unique=False
    )
    op.create_index("ix_fund_requests_status", "fund_requests", ["status"], unique=False)
    op.create_table(
        "fund_request_actions",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("fund_request_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column(
            "step",
            sa.Enum(
                "SUBMIT",
                "DEPT_APPROVAL",
                "FUNDS_CHECK",
                "FINAL_APPROVAL",
                "DISBURSE",
                "RECEIVE",
                "RETIRE",
                "CANCEL",
                name="requeststep",
            ),
            nullable=False,
        ),
        sa.Column(
            "decision",
            sa.Enum(
                "APPROVED", "REJECTED", "AVAILABLE", "UNAVAILABLE", "DONE", name="stepdecision"
            ),
            nullable=False,
        ),
        sa.Column("amount", mysql.DECIMAL(precision=14, scale=2), nullable=True),
        sa.Column("comment", sa.String(length=500), nullable=True),
        sa.Column("actor_user_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("actor_name", sa.String(length=150), nullable=False),
        sa.Column(
            "acted_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name=op.f("fk_fund_request_actions_actor_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["fund_request_id"],
            ["fund_requests.id"],
            name=op.f("fk_fund_request_actions_fund_request_id_fund_requests"),
        ),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ix_fra_request", "fund_request_actions", ["fund_request_id", "acted_at"], unique=False
    )
    grant(NO_DELETE, "fund_requests", "fund_request_actions")


def downgrade() -> None:
    revoke_all("fund_request_actions", "fund_requests")
    # Dropping a table drops its indexes (one is needed by a foreign key until then).
    op.drop_table("fund_request_actions")
    op.drop_table("fund_requests")
