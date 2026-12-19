"""The Conference's name as the church spells it (project owner, decision D5).

The seed (0004) took "Southern-East Tanzania Conference" from the workbook; the church
writes "Southern-Eastern Tanzania Conference". Changed only where the seeded value is
still there: a name already edited in the church profile is left alone.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-19
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = "Southern-East Tanzania Conference"
NEW = "Southern-Eastern Tanzania Conference"


def _rename(before: str, after: str) -> None:
    op.execute(
        f"UPDATE church_profile SET conference_name = '{after}' "  # noqa: S608 - constants
        f"WHERE conference_name = '{before}'"
    )


def upgrade() -> None:
    _rename(OLD, NEW)


def downgrade() -> None:
    _rename(NEW, OLD)
