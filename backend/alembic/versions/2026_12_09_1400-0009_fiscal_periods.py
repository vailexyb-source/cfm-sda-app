"""Month close (Phase 2, step 11): fiscal_periods (Database Design §3.9).

A month without a row is open. The app account may read, add and update rows (close and
reopen), never delete them.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op
from app.core.db_privileges import NO_DELETE, grant, revoke_all

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "fiscal_periods",
        sa.Column("year", mysql.SMALLINT(unsigned=True), autoincrement=False, nullable=False),
        sa.Column("month", mysql.TINYINT(unsigned=True), autoincrement=False, nullable=False),
        sa.Column(
            "status",
            sa.Enum("OPEN", "CLOSED", name="periodstatus"),
            server_default="OPEN",
            nullable=False,
        ),
        sa.Column("closed_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("closed_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("reopened_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("reopened_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("reopen_reason", sa.String(length=500), nullable=True),
        sa.CheckConstraint("month BETWEEN 1 AND 12", name=op.f("ck_fiscal_periods_month_range")),
        sa.ForeignKeyConstraint(
            ["closed_by"], ["users.id"], name=op.f("fk_fiscal_periods_closed_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["reopened_by"], ["users.id"], name=op.f("fk_fiscal_periods_reopened_by_users")
        ),
        sa.PrimaryKeyConstraint("year", "month"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    grant(NO_DELETE, "fiscal_periods")


def downgrade() -> None:
    revoke_all("fiscal_periods")
    op.drop_table("fiscal_periods")
