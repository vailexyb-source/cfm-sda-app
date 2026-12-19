"""Workbook imports kept for review between upload and commit (step 29, BR-ADM-04).

The app account may read, add and change them, never delete: a finished import keeps
its counts and batches; its read workbook (individual giving) is cleared instead.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op
from app.core.db_privileges import NO_DELETE, grant, revoke_all

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "import_jobs",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("file_sha256", sa.CHAR(length=64), nullable=False),
        sa.Column(
            "status",
            sa.Enum("STAGED", "COMMITTED", "DISCARDED", name="importstatus"),
            server_default="STAGED",
            nullable=False,
        ),
        sa.Column("content", sa.JSON(), nullable=True),
        sa.Column("weeks", mysql.SMALLINT(unsigned=True), server_default="0", nullable=False),
        sa.Column("receipts", mysql.SMALLINT(unsigned=True), server_default="0", nullable=False),
        sa.Column(
            "total", mysql.DECIMAL(precision=14, scale=2), server_default="0", nullable=False
        ),
        sa.Column("batch_ids", sa.JSON(), nullable=True),
        sa.Column("created_by", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("finished_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("finished_at", mysql.DATETIME(fsp=6), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_import_jobs_created_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["finished_by"], ["users.id"], name=op.f("fk_import_jobs_finished_by_users")
        ),
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_import_jobs_status", "import_jobs", ["status"], unique=False)
    grant(NO_DELETE, "import_jobs")


def downgrade() -> None:
    revoke_all("import_jobs")
    op.drop_index("ix_import_jobs_status", table_name="import_jobs")
    op.drop_table("import_jobs")
