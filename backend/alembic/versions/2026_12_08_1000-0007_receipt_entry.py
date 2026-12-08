"""Receipt entry (step 7): draft receipts can be removed, and automatic receipt numbers.

- The app account may DELETE from receipts. The service deletes only receipts of DRAFT or
  REJECTED batches: a row typed by mistake, or a mistyped pre-printed number that must be
  freed. Posted receipts are corrected by voiding (BR-RCP-08), never deleted.
- number_sequences row RECEIPT for receipts entered without a pre-printed number
  (BR-RCP-04 "automatic numbering is available as an option").

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-08
"""

from collections.abc import Sequence

from alembic import op
from app.core.db_privileges import grant, revoke

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    grant("DELETE", "receipts")
    op.execute(
        "INSERT INTO number_sequences (code, year, prefix, next_value, pad_length)"
        " VALUES ('RECEIPT', 0, 'A-', 1, 6)"
    )


def downgrade() -> None:
    op.execute("DELETE FROM number_sequences WHERE code = 'RECEIPT' AND year = 0")
    revoke("DELETE", "receipts")
