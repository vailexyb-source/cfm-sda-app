"""Opening balances at go-live (Phase 4, step 26, G10; Database Design §4).

One row per fund, all with the same as-of day: a local fund's money in hand, a
Conference fund's amount still owed. The app account may read, add and change them
(while the month after the day is open), never delete; the audit log keeps the changes.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op
from app.core.db_privileges import NO_DELETE, grant, revoke_all

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "opening_balances",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("fund_account_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("as_of_date", sa.Date(), nullable=False),
        sa.Column("amount", mysql.DECIMAL(precision=14, scale=2), nullable=False),
        sa.Column("updated_by", mysql.BIGINT(unsigned=True), nullable=False),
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
            ["fund_account_id"], ["fund_accounts.id"], name="fk_opening_balances_fund"
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"], ["users.id"], name="fk_opening_balances_updated_by"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("fund_account_id", name="uq_opening_balances_fund"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
        mysql_engine="InnoDB",
    )
    grant(NO_DELETE, "opening_balances")


def downgrade() -> None:
    revoke_all("opening_balances")
    op.drop_table("opening_balances")
