"""Conference remittances, the remittance statement and bank balances (step 14,
BR-BNK-04, BR-BNK-05, BR-RPT-07).

Everything stays in the shared test database, so each test posts its own batch on a
random past day and works with what that batch adds: other runs' figures only add to the
same months, and the checks compare before and after.
"""

import calendar
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient

from app.core.clock import church_today, week_ending
from tests.integration.conftest import MakeUser
from tests.integration.test_banking_api import account, checked_batch, random_day
from tests.integration.test_receipts_api import API, Headers, as_user

pytestmark = pytest.mark.integration


async def fund(client: AsyncClient, headers: Headers, code: str) -> int:
    funds = (await client.get(f"{API}/fund-accounts", headers=headers)).json()
    return int(next(f["id"] for f in funds if f["code"] == code))


async def owed(client: AsyncClient, headers: Headers, year: int, month: int) -> dict[str, Any]:
    response = await client.get(
        f"{API}/remittances/outstanding", params={"year": year, "month": month}, headers=headers
    )
    assert response.status_code == 200, response.text
    return dict(response.json())


def line(body: dict[str, Any], fund_id: int) -> dict[str, Any]:
    return dict(next(f for f in body["funds"] if f["fund_account_id"] == fund_id))


def remittance(year: int, month: int, lines: dict[int, str], **fields: Any) -> dict[str, Any]:
    total = sum((Decimal(a) for a in lines.values()), Decimal(0))
    return {
        "period_year": year,
        "period_month": month,
        "remittance_date": date(year, month, calendar.monthrange(year, month)[1]).isoformat(),
        "total_amount": str(total),
        "lines": [{"fund_account_id": f, "amount": a} for f, a in lines.items()],
        **fields,
    }


async def test_a_month_owes_its_trust_money_until_it_is_remitted(
    client: AsyncClient, make_user: MakeUser
) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    deacon = await as_user(client, make_user, "HEAD_DEACON")
    pastor = await as_user(client, make_user, "PASTOR")
    trust = await fund(client, treasurer, "C_SADAKA_58")
    day = random_day()
    sabbath = week_ending(day)
    year, month = sabbath.year, sabbath.month

    before = line(await owed(client, treasurer, year, month), trust)
    await checked_batch(client, deacon, treasurer, day, "100000")  # 58,000 to the Conference
    after = await owed(client, treasurer, year, month)
    fund_after = line(after, trust)
    assert Decimal(fund_after["owed"]) - Decimal(before["owed"]) == Decimal("58000")
    assert Decimal(fund_after["outstanding"]) >= Decimal("58000")
    assert Decimal(after["outstanding"]) == Decimal(after["owed"]) - Decimal(after["remitted"])

    trust_bank = await account(client, treasurer, "CONFERENCE")
    made = await client.post(
        f"{API}/remittances",
        json=remittance(
            year, month, {trust: "58000"}, reference="TT-1", bank_account_id=trust_bank
        ),
        headers=treasurer,
    )
    assert made.status_code == 201, made.text
    sent = made.json()
    assert (sent["status"], sent["total_amount"]) == ("ACTIVE", "58000.00")
    assert sent["bank_account_name"]
    assert [(x["code"], x["amount"]) for x in sent["lines"]] == [("C_SADAKA_58", "58000.00")]
    left = line(await owed(client, treasurer, year, month), trust)
    assert Decimal(fund_after["outstanding"]) - Decimal(left["outstanding"]) == Decimal("58000")

    # Never more than the month still owes for the fund.
    too_much = str(Decimal(left["outstanding"]) + Decimal("0.01"))
    refused = await client.post(
        f"{API}/remittances", json=remittance(year, month, {trust: too_much}), headers=treasurer
    )
    assert refused.json()["code"] == "REMITTANCE_EXCEEDS_OWED", refused.text
    assert refused.json()["outstanding"] == left["outstanding"]

    statement = await client.get(f"{API}/reports/remittance", params={"year": year}, headers=pastor)
    assert statement.status_code == 200, statement.text
    report = statement.json()
    assert sent["id"] in [r["id"] for r in report["remittances"]]
    assert Decimal(report["months"][month - 1]["remitted"]) >= Decimal("58000")
    assert Decimal(report["owed"]) == sum(Decimal(m["owed"]) for m in report["months"])
    assert Decimal(report["outstanding"]) == Decimal(report["owed"]) - Decimal(report["remitted"])
    excel = await client.get(
        f"{API}/reports/remittance", params={"year": year, "format": "xlsx"}, headers=pastor
    )
    assert (excel.status_code, excel.content[:2]) == (200, b"PK")

    # A wrong remittance is voided with a reason; the month owes the money again.
    url = f"{API}/remittances/{sent['id']}/void"
    assert (await client.post(url, json={"reason": "Bad"}, headers=pastor)).status_code == 403
    voided = await client.post(url, json={"reason": "Kiasi kiliandikwa vibaya"}, headers=treasurer)
    assert voided.json()["status"] == "VOID", voided.text
    again = await client.post(url, json={"reason": "Tena"}, headers=treasurer)
    assert again.json()["code"] == "REMITTANCE_ALREADY_VOID"
    back = line(await owed(client, treasurer, year, month), trust)
    assert back["outstanding"] == fund_after["outstanding"]


async def test_remittance_rules(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    trust = await fund(client, treasurer, "C_SADAKA_58")
    local = await fund(client, treasurer, "L_SADAKA_42")
    local_bank = await account(client, treasurer, "LOCAL")
    today = church_today()

    async def refused(body: dict[str, Any]) -> str:
        response = await client.post(f"{API}/remittances", json=body, headers=treasurer)
        assert response.status_code == 422, response.text
        return str(response.json()["code"])

    assert await refused(remittance(2010, 3, {local: "1"})) == "FUND_NOT_CONFERENCE"
    assert await refused(remittance(2010, 3, {trust: "1"}, total_amount="2")) == (
        "REMITTANCE_TOTAL_MISMATCH"
    )
    repeated = remittance(2010, 3, {trust: "1"})
    repeated["lines"] *= 2
    repeated["total_amount"] = "2"
    assert await refused(repeated) == "REMITTANCE_FUND_REPEATED"
    assert await refused(remittance(2010, 3, {trust: "1"}, bank_account_id=local_bank)) == (
        "BANK_ACCOUNT_NOT_CONFERENCE"
    )
    assert await refused(remittance(2010, 3, {trust: "1"}, remittance_date="2010-02-27")) == (
        "REMITTANCE_BEFORE_PERIOD"
    )
    next_month = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
    future = remittance(next_month.year, next_month.month, {trust: "1"})
    future["remittance_date"] = today.isoformat()
    assert await refused(future) == "PERIOD_IN_FUTURE"


async def test_bank_balances_against_the_books(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    pastor = await as_user(client, make_user, "PASTOR")
    local_bank = await account(client, treasurer, "LOCAL")
    trust_bank = await account(client, treasurer, "CONFERENCE")
    day = church_today() - timedelta(days=1)
    body = {"bank_account_id": local_bank, "as_of_date": day.isoformat(), "balance": "250000"}

    first = await client.post(f"{API}/bank-balances", json=body, headers=treasurer)
    assert first.status_code == 200, first.text
    assert (first.json()["fund_type"], first.json()["balance"]) == ("LOCAL", "250000.00")
    # Recorded again for the same day: it replaces the first, and the audit log says so.
    second = await client.post(
        f"{API}/bank-balances",
        json={**body, "balance": "-1200.50", "statement_ref": "Taarifa Nov"},
        headers=treasurer,
    )
    assert second.json()["id"] == first.json()["id"]
    assert second.json()["balance"] == "-1200.50"
    audit = await client.get(
        f"{API}/audit-logs",
        params={"entity_type": "bank_balance", "entity_id": first.json()["id"]},
        headers=pastor,
    )
    assert {"CREATE", "UPDATE"} <= {e["action"] for e in audit.json()["items"]}

    listed = await client.get(
        f"{API}/bank-balances", params={"bank_account_id": local_bank}, headers=pastor
    )
    assert [b["balance"] for b in listed.json()["items"]] == ["-1200.50"]

    rec = (await client.get(f"{API}/bank-balances/reconciliation", headers=pastor)).json()
    for side in ("conference", "local"):
        r = rec[side]
        assert Decimal(r["difference"]) == Decimal(r["bank"]) - Decimal(r["book"])
        assert r["missing"] == sum(1 for a in r["accounts"] if a["balance"] is None)
    mine = next(a for a in rec["local"]["accounts"] if a["bank_account_id"] == local_bank)
    assert (mine["as_of_date"], mine["balance"]) == (day.isoformat(), "-1200.50")
    trust_row = next(a for a in rec["conference"]["accounts"] if a["bank_account_id"] == trust_bank)
    assert trust_row["balance"] is None  # nothing recorded yet
    earlier = await client.get(
        f"{API}/bank-balances/reconciliation",
        params={"as_of": (day - timedelta(days=1)).isoformat()},
        headers=pastor,
    )
    mine_then = next(
        a for a in earlier.json()["local"]["accounts"] if a["bank_account_id"] == local_bank
    )
    assert mine_then["balance"] is None

    tomorrow = {**body, "as_of_date": (church_today() + timedelta(days=1)).isoformat()}
    future = await client.post(f"{API}/bank-balances", json=tomorrow, headers=treasurer)
    assert future.json()["code"] == "BALANCE_DATE_FUTURE"


async def test_who_may_see_and_record(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    kwaya = next(
        d["id"]
        for d in (await client.get(f"{API}/departments", headers=treasurer)).json()
        if d["code"] == "KWAYA"
    )
    pastor = await as_user(client, make_user, "PASTOR")
    clerk = await as_user(client, make_user, "CLERK")
    leader = await as_user(client, make_user, ("DEPT_LEADER", kwaya))
    params = {"year": 2010, "month": 3}
    assert (
        await client.get(f"{API}/remittances/outstanding", params=params, headers=pastor)
    ).status_code == 200
    for headers in (clerk, leader):  # a department-limited finance reader sees no church totals
        response = await client.get(
            f"{API}/remittances/outstanding", params=params, headers=headers
        )
        assert response.status_code == 403
        assert (
            await client.get(f"{API}/bank-balances/reconciliation", headers=headers)
        ).status_code == 403
    trust = await fund(client, treasurer, "C_SADAKA_58")
    posted = await client.post(
        f"{API}/remittances", json=remittance(2010, 3, {trust: "1"}), headers=pastor
    )
    assert posted.status_code == 403
