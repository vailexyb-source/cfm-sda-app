"""Recreates the end-to-end test database and its users (run by Playwright's global setup).

    DB_NAME=cfm_e2e python -m tests.e2e.reset --out ../frontend/e2e/.state/users.json

Drops and recreates the database named by DB_NAME, migrates it to head and adds one user
per role the browser tests sign in as, with known passwords and two-step secrets, written
to --out as JSON. Refuses unless APP_ENV is development or test and DB_NAME ends in _e2e,
so it can never wipe a real database.
"""

import argparse
import asyncio
import json
import os
import subprocess  # nosec B404 - runs this repo's own alembic
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

import pyotp
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

import app.models  # noqa: F401  (registers every table: all FKs resolve)
from app.core.config import get_settings
from app.core.database import new_engine
from app.core.security import encrypt_secret, hash_password
from app.modules.departments.models import Department
from app.modules.users.models import Role, User, UserRole

BACKEND = Path(__file__).resolve().parents[2]
PASSWORD = "mvua ya masika ni baraka"


@dataclass
class Account:
    key: str
    username: str
    role: str
    mfa: bool
    must_change_password: bool = False
    department: str | None = None  # role limited to this department (code)


ACCOUNTS = [
    Account("admin", "e2e.admin", "ADMIN", mfa=True),
    Account("treasurer", "e2e.treasurer", "TREASURER", mfa=True),
    Account("pastor", "e2e.pastor", "PASTOR", mfa=True),
    Account("clerk", "e2e.clerk", "CLERK", mfa=False),
    Account("deacon", "e2e.deacon", "HEAD_DEACON", mfa=False),
    Account("elder", "e2e.elder", "ELDER", mfa=False, department="KWAYA"),
    Account("leader", "e2e.leader", "DEPT_LEADER", mfa=False, department="KWAYA"),
    # First sign-in: must change the password, then enrol two-step (role requires it).
    Account("newcomer", "e2e.newcomer", "ASST_TREASURER", mfa=False, must_change_password=True),
]


def _check_safe() -> None:
    settings = get_settings()
    if settings.app_env not in ("development", "test"):
        sys.exit("Refused: APP_ENV must be development or test.")
    if not settings.db_name.endswith("_e2e"):
        sys.exit("Refused: DB_NAME must end in _e2e (this script drops the database).")


async def _recreate_database() -> None:
    settings = get_settings()
    # information_schema: any account may connect to it, and it is not the one dropped.
    url = settings.migrate_database_url.set(database="information_schema")
    engine = create_async_engine(url)
    name = settings.db_name  # checked above: ends in _e2e; quoted as an identifier
    async with engine.begin() as conn:
        await conn.execute(text(f"DROP DATABASE IF EXISTS `{name}`"))
        await conn.execute(
            text(f"CREATE DATABASE `{name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        )
    await engine.dispose()


def _migrate() -> None:
    subprocess.run(  # nosec B603 - fixed arguments
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND,
        check=True,
        env=os.environ.copy(),
    )


async def _seed(accounts: list[Account]) -> dict[str, dict[str, object]]:
    engine = new_engine(get_settings().database_url)
    out: dict[str, dict[str, object]] = {}
    async with AsyncSession(engine, expire_on_commit=False) as session:
        for account in accounts:
            secret = pyotp.random_base32() if account.mfa else None
            user = User(
                username=account.username,
                full_name=f"E2E {account.key.title()}",
                password_hash=hash_password(PASSWORD),
                must_change_password=account.must_change_password,
                mfa_enabled=account.mfa,
            )
            session.add(user)
            await session.flush()
            if secret:
                user.mfa_secret_enc = encrypt_secret(secret, f"mfa:user:{user.id}")
            role = (
                await session.execute(select(Role).where(Role.code == account.role))
            ).scalar_one()
            department_id = None
            if account.department:
                department_id = (
                    await session.execute(
                        select(Department.id).where(Department.code == account.department)
                    )
                ).scalar_one()
            session.add(UserRole(user_id=user.id, role_id=role.id, department_id=department_id))
            out[account.key] = {
                **asdict(account),
                "id": user.id,
                "full_name": user.full_name,
                "password": PASSWORD,
                "mfa_secret": secret,
            }
        await session.commit()
    await engine.dispose()
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tests.e2e.reset")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)

    _check_safe()
    asyncio.run(_recreate_database())
    _migrate()
    users = asyncio.run(_seed(ACCOUNTS))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(users, indent=2), encoding="utf-8")
    print(f"E2E database '{get_settings().db_name}' ready with {len(users)} users.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
