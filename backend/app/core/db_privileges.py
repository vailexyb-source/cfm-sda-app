"""Table-level privileges for the runtime account (cfm_app). Used only by Alembic migrations.

The account has no database-wide privileges (Deployment Guide §3.3), so each
table gets exactly what the app needs (Security §7.2 and §8; Database Design §6):

- Business data is never deleted (Database Design §1 rule 4): SELECT, INSERT, UPDATE.
- audit_logs: SELECT, INSERT only.
- Only short-lived or derived rows can be deleted: refresh tokens, role links, and
  receipts with their lines/allocations while their batch is DRAFT or REJECTED (the
  service enforces the status; posted receipts are voided, never deleted).

When the app itself connects as root or as the migration account (allowed in development
only, see Settings), there is no limited account: grants are skipped.
"""

from alembic import op
from app.core.config import get_settings

READ_ONLY = "SELECT"
APPEND_ONLY = "SELECT, INSERT"
NO_DELETE = "SELECT, INSERT, UPDATE"
FULL_DML = "SELECT, INSERT, UPDATE, DELETE"


def _app_account() -> str:
    settings = get_settings()
    user = settings.db_user.replace("'", "''")
    return f"'{user}'@'{settings.db_app_host}'"  # host is validated in Settings


def grant(privileges: str, *tables: str) -> None:
    if get_settings().app_privileged:
        return
    account = _app_account()
    for table in tables:
        op.execute(f"GRANT {privileges} ON `{table}` TO {account}")


def revoke_all(*tables: str) -> None:
    if get_settings().app_privileged:
        return
    account = _app_account()
    for table in tables:
        op.execute(f"REVOKE ALL PRIVILEGES ON `{table}` FROM {account}")


def revoke(privileges: str, *tables: str) -> None:
    """Takes back some privileges (the opposite of a later, additional grant)."""
    if get_settings().app_privileged:
        return
    account = _app_account()
    for table in tables:
        op.execute(f"REVOKE {privileges} ON `{table}` FROM {account}")
