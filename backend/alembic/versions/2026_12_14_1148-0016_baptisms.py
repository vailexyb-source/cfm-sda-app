"""Baptisms (Phase 3, step 20): baptism_events and baptism_records (Database Design §3.2).

An event is a baptism that took place (date, place, officiating pastor). Each person
baptized has one record with its certificate number; a member has at most one record and
a certificate number is used once. Both are business records: the app account never
deletes them.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op
from app.core.db_privileges import NO_DELETE, grant, revoke_all

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "baptism_events",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("location", sa.String(length=150), nullable=False),
        sa.Column("officiating_pastor", sa.String(length=150), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("updated_by", mysql.BIGINT(unsigned=True), nullable=True),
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
        sa.PrimaryKeyConstraint("id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_baptism_events_date", "baptism_events", ["event_date"], unique=False)
    op.create_table(
        "baptism_records",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("baptism_event_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("member_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("certificate_no", sa.String(length=30), nullable=False),
        sa.Column("created_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("updated_by", mysql.BIGINT(unsigned=True), nullable=True),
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
            ["baptism_event_id"],
            ["baptism_events.id"],
            name=op.f("fk_baptism_records_baptism_event_id_baptism_events"),
        ),
        sa.ForeignKeyConstraint(
            ["member_id"], ["members.id"], name=op.f("fk_baptism_records_member_id_members")
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("certificate_no", name="uq_baptism_records_cert"),
        sa.UniqueConstraint("member_id", name="uq_baptism_records_member"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ix_baptism_records_event", "baptism_records", ["baptism_event_id"], unique=False
    )
    grant(NO_DELETE, "baptism_events", "baptism_records")


def downgrade() -> None:
    revoke_all("baptism_records", "baptism_events")
    op.drop_table("baptism_records")
    op.drop_table("baptism_events")
