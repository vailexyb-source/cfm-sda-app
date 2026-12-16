"""Notifications and scheduled jobs (step 24, G8): notifications, asset_expiry_notices,
job_runs (System Design §3.4, Database Design §3.1).

The scheduler (python -m app.jobs) records each run; users mark their notifications
read; expiry notices and job runs are only ever added to (a run is updated once, when
it ends). Nothing here is deleted by the app: a user's notifications go with the user.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op
from app.core.db_privileges import APPEND_ONLY, NO_DELETE, grant, revoke_all

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "job_runs",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("job", sa.String(length=40), nullable=False),
        sa.Column("run_date", sa.Date(), nullable=False),
        sa.Column("status", sa.Enum("RUNNING", "OK", "FAILED", name="jobstatus"), nullable=False),
        sa.Column("detail", sa.String(length=1000), nullable=True),
        sa.Column(
            "started_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.Column("finished_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job", "run_date", name="uq_job_runs_daily"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "notifications",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("user_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("type", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("body", sa.String(length=1000), nullable=True),
        sa.Column("link", sa.String(length=255), nullable=True),
        sa.Column("read_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("emailed_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_notifications_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ix_notifications_user_unread", "notifications", ["user_id", "read_at"], unique=False
    )
    op.create_table(
        "asset_expiry_notices",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("asset_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("expiry_date", sa.Date(), nullable=False),
        sa.Column("stage", sa.Enum("EXPIRING", "EXPIRED", name="expirystage"), nullable=False),
        sa.Column("recipients", mysql.SMALLINT(unsigned=True), nullable=False),
        sa.Column(
            "notified_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["asset_id"], ["assets.id"], name=op.f("fk_asset_expiry_notices_asset_id_assets")
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("asset_id", "expiry_date", "stage", name="uq_asset_expiry_notices"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    grant(NO_DELETE, "notifications", "job_runs")
    grant(APPEND_ONLY, "asset_expiry_notices")


def downgrade() -> None:
    revoke_all("asset_expiry_notices", "notifications", "job_runs")
    op.drop_table("asset_expiry_notices")
    op.drop_table("notifications")
    op.drop_table("job_runs")
