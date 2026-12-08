"""Bank deposits (step 8): a deposit is voided with a reason, like a receipt.

bank_deposits gets void_reason, voided_by and voided_at. The app account already has
SELECT, INSERT, UPDATE on bank_deposits and deposit_batches (0003); nothing is deleted.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("bank_deposits", sa.Column("void_reason", sa.String(length=500), nullable=True))
    op.add_column(
        "bank_deposits", sa.Column("voided_by", mysql.BIGINT(unsigned=True), nullable=True)
    )
    op.add_column("bank_deposits", sa.Column("voided_at", mysql.DATETIME(fsp=6), nullable=True))
    op.create_foreign_key(
        op.f("fk_bank_deposits_voided_by_users"), "bank_deposits", "users", ["voided_by"], ["id"]
    )


def downgrade() -> None:
    op.drop_constraint(op.f("fk_bank_deposits_voided_by_users"), "bank_deposits", "foreignkey")
    op.drop_column("bank_deposits", "voided_at")
    op.drop_column("bank_deposits", "voided_by")
    op.drop_column("bank_deposits", "void_reason")
