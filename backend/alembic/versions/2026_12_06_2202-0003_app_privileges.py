"""Table-level privileges for the runtime account on the Phase 1 tables and views.

See app/core/db_privileges.py for the policy. Later migrations grant on the tables they add.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-06
"""

from collections.abc import Sequence

from app.core.db_privileges import APPEND_ONLY, FULL_DML, NO_DELETE, READ_ONLY, grant, revoke_all

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PRIVILEGES: dict[str, tuple[str, ...]] = {
    APPEND_ONLY: ("audit_logs",),
    FULL_DML: (
        "refresh_tokens",  # expired tokens are purged
        "user_roles",  # role revocation
        "role_permissions",
        "receipt_lines",  # DRAFT batches only (service-enforced)
        "receipt_allocations",  # recomputed with their line
    ),
    NO_DELETE: (
        "church_profile",
        "churches",
        "users",
        "roles",
        "permissions",
        "number_sequences",
        "attachments",
        "households",
        "members",
        "member_status_history",
        "departments",
        "fund_accounts",
        "income_categories",
        "allocation_rules",
        "bank_accounts",
        "collection_batches",
        "receipts",
        "bank_deposits",
        "deposit_batches",
    ),
    READ_ONLY: ("v_posted_allocations", "v_weekly_fund_totals", "v_batch_banking"),
}


def upgrade() -> None:
    for privileges, tables in PRIVILEGES.items():
        grant(privileges, *tables)


def downgrade() -> None:
    for tables in PRIVILEGES.values():
        revoke_all(*tables)
