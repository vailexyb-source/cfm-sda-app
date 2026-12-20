"""The pastor's name in the church profile, for signature lines (G29, G34).

The pastor is appointed by the Conference, often for a whole district, and need not be
in this church's member register, so the name is not a leadership appointment: the
administrator types it in the church profile. Empty until then (lines stay blank).

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "church_profile",
        sa.Column("pastor_name", sa.String(150), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("church_profile", "pastor_name")
