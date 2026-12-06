"""Runs against a migrated MariaDB as the runtime account (cfm_app).

Proves the database itself enforces the rules in Database Design §6 and Security §7-8,
not only the service layer. Skipped when no database is reachable.

    alembic upgrade head && pytest tests/integration
"""

from collections.abc import AsyncIterator
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine

from app.core.config import get_settings

pytestmark = pytest.mark.integration

ACCESS_DENIED = 1142  # "command denied to user ... for table"
CHECK_FAILED = 4025  # "CONSTRAINT ... failed"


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


@pytest.fixture
async def conn(engine: AsyncEngine) -> AsyncIterator[AsyncConnection]:
    """One connection per test inside a transaction that is always rolled back."""
    async with engine.connect() as connection:
        transaction = await connection.begin()
        try:
            yield connection
        finally:
            await transaction.rollback()


def _errno(exc: DBAPIError) -> int:
    return int(exc.orig.args[0])  # type: ignore[union-attr]


async def _make_user(conn: AsyncConnection, username: str) -> int:
    result = await conn.execute(
        text(
            "INSERT INTO users (username, full_name, password_hash) "
            "VALUES (:u, :u, 'not-a-real-hash')"
        ),
        {"u": username},
    )
    return int(result.lastrowid)  # type: ignore[attr-defined]


async def _make_batch(conn: AsyncConnection, prepared_by: int) -> int:
    result = await conn.execute(
        text(
            "INSERT INTO collection_batches (week_ending_date, prepared_by) "
            "VALUES ('2026-12-05', :p)"
        ),
        {"p": prepared_by},
    )
    return int(result.lastrowid)  # type: ignore[attr-defined]


# --- Reference data ------------------------------------------------------------------


async def test_reference_data_is_seeded(conn: AsyncConnection) -> None:
    counts = {
        table: (await conn.execute(text(f"SELECT COUNT(*) FROM {table}"))).scalar_one()
        for table in ("departments", "fund_accounts", "income_categories", "roles")
    }
    assert counts == {
        "departments": 26,
        "fund_accounts": 17,
        "income_categories": 16,
        "roles": 11,
    }


async def test_active_split_rules_sum_to_100_per_category(conn: AsyncConnection) -> None:
    rows = await conn.execute(
        text(
            "SELECT ic.code, SUM(ar.percentage), SUM(ar.receives_remainder) "
            "FROM allocation_rules ar JOIN income_categories ic ON ic.id = ar.income_category_id "
            "WHERE ar.effective_to IS NULL GROUP BY ic.code"
        )
    )
    for code, total, remainder_rules in rows:
        assert total == Decimal("100.00"), code
        assert remainder_rules == 1, code


# --- Privileges of the runtime account -----------------------------------------------


async def test_audit_log_is_append_only(conn: AsyncConnection) -> None:
    await conn.execute(text("INSERT INTO audit_logs (action, entity_type) VALUES ('TEST', 'test')"))
    for statement in ("UPDATE audit_logs SET action = 'X'", "DELETE FROM audit_logs"):
        with pytest.raises(DBAPIError) as caught:
            await conn.execute(text(statement))
        assert _errno(caught.value) == ACCESS_DENIED, statement


@pytest.mark.parametrize(
    "table",
    ["members", "receipts", "collection_batches", "bank_deposits", "allocation_rules", "users"],
)
async def test_business_records_cannot_be_deleted(conn: AsyncConnection, table: str) -> None:
    with pytest.raises(DBAPIError) as caught:
        await conn.execute(text(f"DELETE FROM {table} WHERE id = 0"))
    assert _errno(caught.value) == ACCESS_DENIED


async def test_runtime_account_cannot_change_the_schema(conn: AsyncConnection) -> None:
    with pytest.raises(DBAPIError) as caught:
        await conn.execute(text("ALTER TABLE members ADD COLUMN x INT"))
    assert _errno(caught.value) == ACCESS_DENIED


async def test_reporting_views_are_readable(conn: AsyncConnection) -> None:
    for view in ("v_posted_allocations", "v_weekly_fund_totals", "v_batch_banking"):
        await conn.execute(text(f"SELECT * FROM {view} LIMIT 1"))


# --- Constraints ---------------------------------------------------------------------


async def test_batch_preparer_cannot_verify_it(conn: AsyncConnection) -> None:
    treasurer = await _make_user(conn, "it_treasurer")
    deacon = await _make_user(conn, "it_deacon")
    batch = await _make_batch(conn, prepared_by=treasurer)

    with pytest.raises(DBAPIError) as caught:
        await conn.execute(
            text("UPDATE collection_batches SET verified_by = :u WHERE id = :b"),
            {"u": treasurer, "b": batch},
        )
    assert _errno(caught.value) == CHECK_FAILED

    await conn.execute(
        text("UPDATE collection_batches SET verified_by = :u WHERE id = :b"),
        {"u": deacon, "b": batch},
    )


async def test_receipt_totals_must_equal_conference_plus_local(conn: AsyncConnection) -> None:
    user = await _make_user(conn, "it_totals")
    batch = await _make_batch(conn, prepared_by=user)
    insert = text(
        "INSERT INTO receipts (batch_id, receipt_no, line_no, giver_type, giver_name, "
        "total_amount, conference_total, local_total, created_by) "
        "VALUES (:b, :no, 1, 'ANONYMOUS', 'SHEMASI MKUU', :t, :c, :l, :u)"
    )
    await conn.execute(
        insert, {"b": batch, "no": "IT-1", "t": "1000.00", "c": "580.00", "l": "420.00", "u": user}
    )
    with pytest.raises(DBAPIError) as caught:
        await conn.execute(
            insert,
            {"b": batch, "no": "IT-2", "t": "1000.00", "c": "580.00", "l": "400.00", "u": user},
        )
    assert _errno(caught.value) == CHECK_FAILED


async def test_member_receipt_needs_a_member(conn: AsyncConnection) -> None:
    user = await _make_user(conn, "it_giver")
    batch = await _make_batch(conn, prepared_by=user)
    with pytest.raises(DBAPIError) as caught:
        await conn.execute(
            text(
                "INSERT INTO receipts (batch_id, receipt_no, line_no, giver_type, giver_name, "
                "created_by) VALUES (:b, 'IT-3', 1, 'MEMBER', 'No Member', :u)"
            ),
            {"b": batch, "u": user},
        )
    assert _errno(caught.value) == CHECK_FAILED


async def test_receipt_numbers_are_unique(conn: AsyncConnection) -> None:
    user = await _make_user(conn, "it_unique")
    batch = await _make_batch(conn, prepared_by=user)
    insert = text(
        "INSERT INTO receipts (batch_id, receipt_no, line_no, giver_type, giver_name, created_by) "
        "VALUES (:b, '1341121', :n, 'VISITOR', 'Mgeni', :u)"
    )
    await conn.execute(insert, {"b": batch, "n": 1, "u": user})
    with pytest.raises(DBAPIError):
        await conn.execute(insert, {"b": batch, "n": 2, "u": user})


async def test_church_profile_is_a_singleton(conn: AsyncConnection) -> None:
    with pytest.raises(DBAPIError) as caught:
        await conn.execute(text("INSERT INTO church_profile (id, name) VALUES (2, 'Another')"))
    assert _errno(caught.value) == CHECK_FAILED
