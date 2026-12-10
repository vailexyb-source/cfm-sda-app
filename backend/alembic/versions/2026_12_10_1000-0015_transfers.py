"""Membership transfers (Phase 3, step 19): membership_transfers (Database Design §3.2).

OUT goes REQUESTED -> BOARD_APPROVED -> LETTER_SENT -> COMPLETED; IN goes REQUESTED ->
COMPLETED (a check keeps IN off the OUT-only steps); either can be REJECTED or CANCELLED,
with close_reason. open_flag (generated) under a unique key allows one open transfer per
member. Transfers are business records: the app account never deletes them.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op
from app.core.db_privileges import NO_DELETE, grant, revoke_all

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "membership_transfers",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("member_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("direction", sa.Enum("IN", "OUT", name="direction"), nullable=False),
        sa.Column("other_church_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("request_date", sa.Date(), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column("board_vote_date", sa.Date(), nullable=True),
        sa.Column("board_minute_ref", sa.String(length=60), nullable=True),
        sa.Column("letter_no", sa.String(length=40), nullable=True),
        sa.Column("letter_date", sa.Date(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "REQUESTED",
                "BOARD_APPROVED",
                "LETTER_SENT",
                "COMPLETED",
                "REJECTED",
                "CANCELLED",
                name="transferstatus",
            ),
            server_default="REQUESTED",
            nullable=False,
        ),
        sa.Column("completed_date", sa.Date(), nullable=True),
        sa.Column("close_reason", sa.String(length=500), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "open_flag",
            mysql.TINYINT(),
            sa.Computed(
                "IF(status IN ('REQUESTED', 'BOARD_APPROVED', 'LETTER_SENT'), 1, NULL)",
                persisted=True,
            ),
            nullable=True,
        ),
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
        sa.CheckConstraint(
            "direction = 'OUT' OR status IN ('REQUESTED', 'COMPLETED', 'REJECTED', 'CANCELLED')",
            name=op.f("ck_membership_transfers_in_steps"),
        ),
        sa.ForeignKeyConstraint(
            ["member_id"], ["members.id"], name=op.f("fk_membership_transfers_member_id_members")
        ),
        sa.ForeignKeyConstraint(
            ["other_church_id"],
            ["churches.id"],
            name=op.f("fk_membership_transfers_other_church_id_churches"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("member_id", "open_flag", name="uq_transfers_one_open"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_transfers_member", "membership_transfers", ["member_id"], unique=False)
    op.create_index("ix_transfers_status", "membership_transfers", ["status"], unique=False)
    grant(NO_DELETE, "membership_transfers")


def downgrade() -> None:
    revoke_all("membership_transfers")
    op.drop_table("membership_transfers")
