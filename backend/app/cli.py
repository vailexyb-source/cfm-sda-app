"""Operator commands.

    uv run python -m app.cli create-admin --username admin --full-name "Jina Kamili"
    uv run python -m app.cli openapi > ../frontend/openapi.json

Creates the first administrator, who has no financial rights (Security §4.2) and must
change the printed temporary password and enrol MFA at first login. Refuses to run if an
active ADMIN already exists: further users are created in the app.
"""

import argparse
import asyncio
import json
import sys

from sqlalchemy import select

from app.core import audit
from app.core.audit import RequestContext
from app.core.database import get_engine, get_sessionmaker
from app.core.security import hash_password
from app.modules.users.models import Role, User, UserRole
from app.modules.users.repository import normalize_username
from app.modules.users.service import generate_temporary_password


async def create_admin(username: str, full_name: str, email: str | None) -> int:
    async with get_sessionmaker()() as session:
        admin_role = (
            await session.execute(select(Role).where(Role.code == "ADMIN"))
        ).scalar_one_or_none()
        if admin_role is None:
            print("ADMIN role missing: run `alembic upgrade head` first.", file=sys.stderr)
            return 1
        existing = await session.execute(
            select(User.id)
            .join(UserRole, UserRole.user_id == User.id)
            .where(UserRole.role_id == admin_role.id, User.is_active.is_(True))
            .limit(1)
        )
        if existing.first() is not None:
            print(
                "An active administrator already exists; create users in the app.", file=sys.stderr
            )
            return 1

        password = generate_temporary_password()
        user = User(
            username=normalize_username(username),
            full_name=full_name,
            email=email.lower() if email else None,
            password_hash=hash_password(password),
            must_change_password=True,
        )
        session.add(user)
        await session.flush()
        session.add(UserRole(user_id=user.id, role_id=admin_role.id))
        audit.record(
            session,
            RequestContext(user_agent="app.cli"),
            action="CREATE",
            entity_type="user",
            entity_id=user.id,
            after={"username": user.username, "roles": ["ADMIN"]},
        )
        await session.commit()

    await get_engine().dispose()
    print(f"Administrator '{user.username}' created.")
    print(f"Temporary password (shown once): {password}")
    print("At first login you must change it and set up two-step verification.")
    return 0


def export_openapi() -> int:
    """Prints the API schema the frontend's typed client is generated from (Tech Stack §1).

    Built from the code, not a running server, so it works without a database and in
    production mode, where the /api/openapi.json route is switched off.
    """
    from app.main import create_app

    text = json.dumps(create_app().openapi(), indent=2, sort_keys=True, ensure_ascii=False)
    # Bytes, so Windows writes the same UTF-8 and LF line ends as Linux (CI compares them).
    sys.stdout.buffer.write(text.encode("utf-8") + b"\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    admin = commands.add_parser("create-admin", help="create the first administrator")
    admin.add_argument("--username", required=True)
    admin.add_argument("--full-name", required=True)
    admin.add_argument("--email")
    commands.add_parser("openapi", help="print the OpenAPI schema (for the frontend client)")
    args = parser.parse_args(argv)

    if args.command == "create-admin":
        return asyncio.run(create_admin(args.username, args.full_name, args.email))
    if args.command == "openapi":
        return export_openapi()
    return 2


if __name__ == "__main__":
    sys.exit(main())
