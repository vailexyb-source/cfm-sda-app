"""Opening balances at go-live (G10): /opening-balances and how balances use them.

Opening balances are one set for the whole church and the app account cannot delete
them, so each test sets them for a day long before any test data (only the opening
amounts then come on top of every balance) and removes them afterwards with the
migration account. A database that already holds real opening balances skips.
"""

from collections.abc import AsyncIterator
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.core.config import get_settings
from tests.integration.conftest import MakeUser, bearer, login

API = "/api/v1"
DAY = "1999-12-31"
Headers = dict[str, str]


async def as_user(
    client: AsyncClient, make_user: MakeUser, *roles: str | tuple[str, int]
) -> Headers:
    user = await make_user(*roles, mfa="TREASURER" in roles or "PASTOR" in roles)
    return bearer(await login(client, user, user.otp() if user.mfa_secret else None))


async def _clear() -> None:
    admin = create_async_engine(get_settings().migrate_database_url)
    try:
        async with admin.begin() as db:
            await db.execute(text("DELETE FROM opening_balances"))
            await db.execute(text("DELETE FROM fiscal_periods WHERE year = 2000 AND month = 1"))
    finally:
        await admin.dispose()


@pytest.fixture
async def openings(engine: AsyncEngine) -> AsyncIterator[None]:
    async with engine.connect() as db:
        if (await db.execute(text("SELECT COUNT(*) FROM opening_balances"))).scalar_one():
            pytest.skip("this database holds real opening balances")
    try:
        await _clear()
    except (OperationalError, ProgrammingError):
        pytest.skip("needs the migration account to remove the test's opening balances")
    yield
    await _clear()


async def fund_ids(client: AsyncClient, headers: Headers) -> dict[str, int]:
    funds = (await client.get(f"{API}/fund-accounts", headers=headers)).json()
    return {f["code"]: f["id"] for f in funds}


def line(body: dict[str, Any], fund_id: int) -> dict[str, Any]:
    return next(x for x in body["lines"] if x["fund_account_id"] == fund_id)


async def test_the_treasurer_sets_opening_balances_and_the_books_start_from_them(
    client: AsyncClient, make_user: MakeUser, openings: None
) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    pastor = await as_user(client, make_user, "PASTOR")
    ids = await fund_ids(client, treasurer)
    mnacho, zaka = ids["L_MNACHO"], ids["C_ZAKA"]

    empty = (await client.get(f"{API}/opening-balances", headers=treasurer)).json()
    assert (empty["as_of_date"], empty["editable"], empty["local_total"]) == (None, True, "0.00")
    assert line(empty, mnacho)["amount"] == "0.00"
    books = (await client.get(f"{API}/bank-balances/reconciliation", headers=treasurer)).json()

    body = {
        "as_of_date": DAY,
        "lines": [
            {"fund_account_id": mnacho, "amount": "1000.00"},
            {"fund_account_id": zaka, "amount": "250.00"},
        ],
    }
    saved = await client.put(f"{API}/opening-balances", json=body, headers=treasurer)
    assert saved.status_code == 200, saved.text
    out = saved.json()
    assert (out["as_of_date"], out["local_total"], out["conference_total"]) == (
        DAY,
        "1000.00",
        "250.00",
    )
    assert out["updated_by_name"]

    after = (await client.get(f"{API}/bank-balances/reconciliation", headers=treasurer)).json()
    for kind, amount in (("local", "1000.00"), ("conference", "250.00")):
        assert Decimal(after[kind]["book"]) - Decimal(books[kind]["book"]) == Decimal(amount)

    # What was still owed to the Conference counts as owed before the next month.
    later = (
        await client.get(f"{API}/remittances/outstanding?year=2000&month=1", headers=treasurer)
    ).json()
    assert Decimal(later["earlier_outstanding"]) == Decimal("250.00"), later

    # In the year of the opening day, Salio starts from the local opening amounts.
    report = await client.get(
        f"{API}/reports/income-expenditure-budget?year=2000&month=1", headers=treasurer
    )
    assert report.status_code == 200, report.text
    ytd = report.json()
    assert Decimal(ytd["balance"]) == Decimal("1000.00") + Decimal(
        ytd["local"]["actual"]
    ) - Decimal(ytd["expense"]["actual"])

    # Changing one amount keeps the others; the pastor reads without changing.
    again = await client.put(
        f"{API}/opening-balances",
        json={"as_of_date": DAY, "lines": [{"fund_account_id": mnacho, "amount": "-50.00"}]},
        headers=treasurer,
    )
    assert again.json()["local_total"] == "-50.00"
    assert line(again.json(), zaka)["amount"] == "250.00"
    seen = (await client.get(f"{API}/opening-balances", headers=pastor)).json()
    assert (seen["editable"], seen["conference_total"]) == (False, "250.00")
    refused = await client.put(f"{API}/opening-balances", json=body, headers=pastor)
    assert refused.status_code == 403


async def test_opening_balances_are_refused_when_wrong_or_locked(
    client: AsyncClient, make_user: MakeUser, engine: AsyncEngine, openings: None
) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    leader = await as_user(client, make_user, ("DEPT_LEADER", 6))  # 6 = KWAYA
    mnacho = (await fund_ids(client, treasurer))["L_MNACHO"]
    one = {"fund_account_id": mnacho, "amount": "10.00"}

    assert (await client.get(f"{API}/opening-balances", headers=leader)).status_code == 403
    future = await client.put(
        f"{API}/opening-balances",
        json={"as_of_date": "2999-01-01", "lines": [one]},
        headers=treasurer,
    )
    assert future.json()["code"] == "OPENING_DATE_FUTURE"
    twice = await client.put(
        f"{API}/opening-balances", json={"as_of_date": DAY, "lines": [one, one]}, headers=treasurer
    )
    assert twice.json()["code"] == "OPENING_FUND_REPEATED"
    unknown = await client.put(
        f"{API}/opening-balances",
        json={"as_of_date": DAY, "lines": [{"fund_account_id": 999999999, "amount": "1.00"}]},
        headers=treasurer,
    )
    assert unknown.json()["code"] == "FUND_NOT_FOUND"
    ok = await client.put(
        f"{API}/opening-balances", json={"as_of_date": DAY, "lines": [one]}, headers=treasurer
    )
    assert ok.status_code == 200, ok.text

    # Once the month after the day is closed, the opening balances stay as they are.
    admin = create_async_engine(get_settings().migrate_database_url)
    try:
        async with admin.begin() as db:
            await db.execute(
                text("INSERT INTO fiscal_periods (year, month, status) VALUES (2000, 1, 'CLOSED')")
            )
    finally:
        await admin.dispose()
    locked = (await client.get(f"{API}/opening-balances", headers=treasurer)).json()
    assert locked["editable"] is False
    closed = await client.put(
        f"{API}/opening-balances", json={"as_of_date": DAY, "lines": [one]}, headers=treasurer
    )
    assert (closed.status_code, closed.json()["code"]) == (422, "PERIOD_CLOSED")
