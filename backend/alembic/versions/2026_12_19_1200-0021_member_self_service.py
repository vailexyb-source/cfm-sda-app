"""Members see their own giving statement (BRS §8.3 Q3, step 30).

A new role MEMBER (Mshiriki) holds one new permission, giving.own: read the giving
statement of the member one's account is linked to (users.member_id), and nothing else.
A staff member who also wants to see their own giving is given MEMBER as well.

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-19
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "INSERT INTO roles (code, name, description) VALUES ('MEMBER', 'Mshiriki (Member)', "
        "'Own giving statement only; the account is linked to the member')"
    )
    op.execute(
        "INSERT INTO permissions (code, description) VALUES "
        "('giving.own', 'See the giving statement of the member linked to one''s account')"
    )
    op.execute(
        "INSERT INTO role_permissions (role_id, permission_id) "
        "SELECT r.id, p.id FROM roles r JOIN permissions p "
        "ON r.code = 'MEMBER' AND p.code = 'giving.own'"
    )


def downgrade() -> None:
    # Grants and role permissions go with them (ON DELETE CASCADE on role_permissions;
    # user_roles rows of MEMBER are removed first).
    op.execute(
        "DELETE ur FROM user_roles ur JOIN roles r ON r.id = ur.role_id WHERE r.code = 'MEMBER'"
    )
    op.execute("DELETE FROM permissions WHERE code = 'giving.own'")
    op.execute("DELETE FROM roles WHERE code = 'MEMBER'")
