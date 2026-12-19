"""Async SQLAlchemy engine, declarative base and the per-request session dependency."""

from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Any

from sqlalchemy import URL, MetaData
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings

# Deterministic constraint names so Alembic autogenerate produces stable migrations.
NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


# Every connection works in UTC, whatever the server's own time zone: timestamps
# (CURRENT_TIMESTAMP defaults, the audit log) are stored in UTC and shown in the church's
# time zone. The server setting (deploy/mariadb/cfm.cnf) says the same; a development or
# CI server that runs in local time no longer shifts them.
UTC_SESSION: dict[str, object] = {"init_command": "SET time_zone = '+00:00'"}


def new_engine(url: str | URL, **options: Any) -> AsyncEngine:
    """An engine whose connections run in UTC (see UTC_SESSION)."""
    return create_async_engine(url, connect_args=UTC_SESSION, **options)


@lru_cache
def get_engine() -> AsyncEngine:
    return new_engine(get_settings().database_url, pool_pre_ping=True, pool_recycle=3600)


@lru_cache
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one session per request; services own the transaction."""
    async with get_sessionmaker()() as session:
        yield session
