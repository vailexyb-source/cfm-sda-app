"""Fixtures for tests that need a migrated MariaDB. Everything skips when none is reachable."""

import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass

import pyotp
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine

from app.core.config import get_settings
from app.core.database import get_sessionmaker
from app.core.security import encrypt_secret, hash_password
from app.main import create_app
from app.modules.users.models import Role, User, UserRole

PASSWORD = "mvua ya leo ni nyingi"


@pytest.fixture(scope="session")
async def engine() -> AsyncIterator[AsyncEngine]:
    """Checked once per session, so a missing database skips quickly."""
    db_engine = create_async_engine(get_settings().database_url)
    try:
        async with db_engine.connect():
            pass
    except OperationalError as exc:
        await db_engine.dispose()
        pytest.skip(f"no database: {exc.orig}")
    yield db_engine
    await db_engine.dispose()


@pytest.fixture(scope="session", autouse=True)
async def free_test_years(engine: AsyncEngine) -> None:
    """Budget and leadership tests each take a year from 2030 to 2100 that is still free
    (one approved budget and one term a year). On a database that is reused between runs
    those years run out, and the tests would then skip, so the rows of those years (made
    only by tests) are removed first. Needs the migration account: the app account
    cannot delete them."""
    admin = create_async_engine(get_settings().migrate_database_url)
    try:
        async with admin.begin() as db:
            await db.execute(text("DELETE FROM budgets WHERE fiscal_year >= 2030"))
            terms = "term_id IN (SELECT id FROM leadership_terms WHERE term_year >= 2030)"
            await db.execute(
                text("UPDATE leader_appointments SET replaces_id = NULL WHERE " + terms)
            )
            await db.execute(text("DELETE FROM leader_appointments WHERE " + terms))
            await db.execute(text("DELETE FROM leadership_terms WHERE term_year >= 2030"))
    except (OperationalError, ProgrammingError):
        pass  # no migration account here: the tests skip when years run out
    finally:
        await admin.dispose()


@pytest.fixture
async def conn(engine: AsyncEngine) -> AsyncIterator[AsyncConnection]:
    """One connection per test inside a transaction that is always rolled back."""
    async with engine.connect() as connection:
        transaction = await connection.begin()
        try:
            yield connection
        finally:
            await transaction.rollback()


@pytest.fixture
async def client(engine: AsyncEngine) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=create_app()), base_url="http://test"
    ) as http:
        yield http


@dataclass
class TestUser:
    id: int
    username: str
    password: str
    mfa_secret: str | None

    def otp(self) -> str:
        assert self.mfa_secret
        return pyotp.TOTP(self.mfa_secret).now()


MakeUser = Callable[..., Awaitable[TestUser]]


@pytest.fixture
def make_user(engine: AsyncEngine) -> MakeUser:
    """Committed users with unique names (the app account cannot delete users).

    mfa=True enrols MFA with a known secret so tests can generate codes; member_id links
    the account to a member (e.g. an asset custodian); email is for alert tests."""

    async def factory(
        *roles: str | tuple[str, int],
        must_change_password: bool = False,
        mfa: bool = False,
        member_id: int | None = None,
        email: str | None = None,
    ) -> TestUser:
        username = f"t_{uuid.uuid4().hex[:12]}"
        secret = pyotp.random_base32() if mfa else None
        async with get_sessionmaker()() as session:
            user = User(
                username=username,
                full_name=f"Test {username}",
                password_hash=hash_password(PASSWORD),
                must_change_password=must_change_password,
                mfa_enabled=mfa,
                member_id=member_id,
                email=email,
            )
            session.add(user)
            await session.flush()
            if secret:
                user.mfa_secret_enc = encrypt_secret(secret, f"mfa:user:{user.id}")
            for grant in roles:
                code, dept = (grant, None) if isinstance(grant, str) else grant
                role = (await session.execute(select(Role).where(Role.code == code))).scalar_one()
                session.add(UserRole(user_id=user.id, role_id=role.id, department_id=dept))
            await session.commit()
            return TestUser(user.id, username, PASSWORD, secret)

    return factory


async def login(client: AsyncClient, user: TestUser, otp: str | None = None) -> str:
    body = {"username": user.username, "password": user.password}
    if otp or user.mfa_secret:
        body["otp"] = otp or user.otp()
    response = await client.post("/api/v1/auth/login", json=body)
    assert response.status_code == 200, response.text
    return str(response.json()["access_token"])


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
