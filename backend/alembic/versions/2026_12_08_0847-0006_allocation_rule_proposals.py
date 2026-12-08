"""Split-rule change proposals: proposed by the treasurer, approved by the pastor
(Security §4.2, BR-CFG-02, BR-CFG-04).

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op
from app.core.db_privileges import APPEND_ONLY, NO_DELETE, grant, revoke_all

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = {
    "mysql_charset": "utf8mb4",
    "mysql_collate": "utf8mb4_unicode_ci",
    "mysql_engine": "InnoDB",
}


def upgrade() -> None:
    op.create_table(
        "allocation_rule_proposals",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("income_category_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column(
            "status",
            sa.Enum("PENDING", "APPROVED", "REJECTED", "CANCELLED", name="proposalstatus"),
            server_default="PENDING",
            nullable=False,
        ),
        sa.Column("proposed_by", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("decided_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("decided_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("decision_note", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "decided_by IS NULL OR decided_by <> proposed_by",
            name=op.f("ck_allocation_rule_proposals_maker_checker"),
        ),
        sa.ForeignKeyConstraint(["decided_by"], ["users.id"], name="fk_alloc_proposals_decided_by"),
        sa.ForeignKeyConstraint(
            ["income_category_id"],
            ["income_categories.id"],
            name="fk_alloc_proposals_category",
        ),
        sa.ForeignKeyConstraint(
            ["proposed_by"],
            ["users.id"],
            name="fk_alloc_proposals_proposed_by",
        ),
        sa.PrimaryKeyConstraint("id"),
        **TABLE,
    )
    op.create_index(
        "ix_alloc_proposals_category",
        "allocation_rule_proposals",
        ["income_category_id", "status"],
    )
    op.create_table(
        "allocation_rule_proposal_lines",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("proposal_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("fund_account_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("percentage", mysql.DECIMAL(precision=5, scale=2), nullable=False),
        sa.Column("receives_remainder", sa.Boolean(), server_default="0", nullable=False),
        sa.CheckConstraint(
            "percentage > 0 AND percentage <= 100",
            name=op.f("ck_allocation_rule_proposal_lines_percentage_range"),
        ),
        sa.ForeignKeyConstraint(
            ["fund_account_id"],
            ["fund_accounts.id"],
            name="fk_alloc_proposal_lines_fund",
        ),
        sa.ForeignKeyConstraint(
            ["proposal_id"],
            ["allocation_rule_proposals.id"],
            name="fk_alloc_proposal_lines_proposal",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("proposal_id", "fund_account_id", name="uq_alloc_proposal_lines_fund"),
        **TABLE,
    )
    # A proposal is kept whatever its outcome; its lines never change once written.
    grant(NO_DELETE, "allocation_rule_proposals")
    grant(APPEND_ONLY, "allocation_rule_proposal_lines")


def downgrade() -> None:
    revoke_all("allocation_rule_proposals", "allocation_rule_proposal_lines")
    op.drop_table("allocation_rule_proposal_lines")
    # The index goes with the table (MariaDB refuses to drop it first: a foreign key uses it).
    op.drop_table("allocation_rule_proposals")
