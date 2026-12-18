"""The church board's answers of 2026-12-18 (BRS §8.3, Q2 and Q6).

Q2: "AMO/Dorkas" and "Mnacho" are two funds. The receipt column AMO/Dorkas no longer
says "(Mnacho)", and Mnacho gets its own receipt column and local fund, right after
AMO/Dorkas, with all its money going to that fund (from the same date as the other
seeded rules). Money already entered under AMO/Dorkas stays there.

Q6: only the Pastor approves fund requests (final step) and asset disposals; the Head
Elder no longer does.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-18
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

HEAD_ELDER_PERMS = (
    "FROM role_permissions rp JOIN roles r ON r.id = rp.role_id "
    "JOIN permissions p ON p.id = rp.permission_id WHERE r.code = 'HEAD_ELDER' "
    "AND p.code IN ('requests.approve_final', 'assets.dispose_approve')"
)

SHIFT_FUNDS_DOWN = (
    "UPDATE fund_accounts t JOIN (SELECT display_order AS amo FROM fund_accounts "
    "WHERE code = 'L_AMO_DORKAS') a ON t.display_order > a.amo "
    "SET t.display_order = t.display_order + 1"
)
SHIFT_CATEGORIES_DOWN = (
    "UPDATE income_categories t JOIN (SELECT display_order AS amo FROM income_categories "
    "WHERE code = 'AMO_DORKAS') a ON t.display_order > a.amo "
    "SET t.display_order = t.display_order + 1"
)


def upgrade() -> None:
    op.execute("UPDATE income_categories SET name_sw = 'AMO/Dorkas' WHERE code = 'AMO_DORKAS'")
    # Mnacho goes right after AMO/Dorkas, so everything after it moves down one place.
    op.execute(SHIFT_FUNDS_DOWN)
    op.execute(
        "INSERT INTO fund_accounts (code, name_sw, name_en, fund_type, display_order) "
        "SELECT 'L_MNACHO', 'Mnacho', 'Mnacho', 'LOCAL', display_order + 1 "
        "FROM fund_accounts WHERE code = 'L_AMO_DORKAS'"
    )
    op.execute(SHIFT_CATEGORIES_DOWN)
    op.execute(
        "INSERT INTO income_categories (code, name_sw, name_en, grid_group, display_order) "
        "SELECT 'MNACHO', 'Mnacho', 'Mnacho', 'LOCAL', display_order + 1 "
        "FROM income_categories WHERE code = 'AMO_DORKAS'"
    )
    op.execute(
        "INSERT INTO allocation_rules "
        "(income_category_id, fund_account_id, percentage, receives_remainder, effective_from) "
        "SELECT c.id, f.id, 100.00, 1, r.effective_from "
        "FROM income_categories c, fund_accounts f, allocation_rules r "
        "JOIN income_categories amo ON amo.id = r.income_category_id "
        "WHERE c.code = 'MNACHO' AND f.code = 'L_MNACHO' AND amo.code = 'AMO_DORKAS' "
        "AND r.effective_to IS NULL"
    )
    op.execute("DELETE rp " + HEAD_ELDER_PERMS)


def downgrade() -> None:
    op.execute(
        "INSERT INTO role_permissions (role_id, permission_id) "
        "SELECT r.id, p.id FROM roles r, permissions p WHERE r.code = 'HEAD_ELDER' "
        "AND p.code IN ('requests.approve_final', 'assets.dispose_approve')"
    )
    # Fails, as it should, once receipts were entered under Mnacho.
    op.execute(
        "DELETE r FROM allocation_rules r JOIN income_categories c "
        "ON c.id = r.income_category_id WHERE c.code = 'MNACHO'"
    )
    op.execute("DELETE FROM income_categories WHERE code = 'MNACHO'")
    op.execute(
        "UPDATE income_categories t JOIN (SELECT display_order AS amo FROM income_categories "
        "WHERE code = 'AMO_DORKAS') a ON t.display_order > a.amo + 1 "
        "SET t.display_order = t.display_order - 1"
    )
    op.execute("DELETE FROM fund_accounts WHERE code = 'L_MNACHO'")
    op.execute(
        "UPDATE fund_accounts t JOIN (SELECT display_order AS amo FROM fund_accounts "
        "WHERE code = 'L_AMO_DORKAS') a ON t.display_order > a.amo + 1 "
        "SET t.display_order = t.display_order - 1"
    )
    op.execute(
        "UPDATE income_categories SET name_sw = 'AMO/Dorkas (Mnacho)' WHERE code = 'AMO_DORKAS'"
    )
