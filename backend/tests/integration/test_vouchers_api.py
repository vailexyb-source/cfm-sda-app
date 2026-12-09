"""Payment vouchers, paying fund requests and the Matumizi register (step 13,
BR-EXP-05..09, BRL-06..08).

Vouchers are committed in the shared test database and spend real fund balances, so each
test first posts a batch of its own (on a random past day) that puts money in the local
offering fund, and spends less than that. Vouchers are dated today: an open month.
"""

import random
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient

from app.core.clock import church_today
from tests.integration.conftest import MakeUser
from tests.integration.test_banking_api import checked_batch, random_day
from tests.integration.test_fund_requests_api import department, new_request, step
from tests.integration.test_receipts_api import API, Headers, as_user

pytestmark = pytest.mark.integration

TODAY = church_today()


async def fund(client: AsyncClient, headers: Headers, code: str) -> int:
    funds = (await client.get(f"{API}/fund-accounts", headers=headers)).json()
    return int(next(f["id"] for f in funds if f["code"] == code))


async def funded(client: AsyncClient, make_user: MakeUser, treasurer: Headers) -> int:
    """The local offering fund, after a batch that adds 42,000 to it."""
    deacon = await as_user(client, make_user, "HEAD_DEACON")
    await checked_batch(client, deacon, treasurer, random_day(), "100000")
    return await fund(client, treasurer, "L_SADAKA_42")


def voucher(fund_id: int, department_id: int, amount: str, **fields: Any) -> dict[str, Any]:
    return {
        "pv_date": TODAY.isoformat(),
        "fund_account_id": fund_id,
        "payment_method": "CASH",
        "department_id": department_id,
        "payee": "TANESCO",
        "description": "Bili ya umeme",
        "amount": amount,
        **fields,
    }


async def act(
    client: AsyncClient, headers: Headers, voucher_id: int, action: str, **body: Any
) -> Any:
    return await client.post(f"{API}/vouchers/{voucher_id}/{action}", json=body, headers=headers)


async def test_a_direct_voucher_is_approved_posted_and_voided(
    client: AsyncClient, make_user: MakeUser
) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    pastor = await as_user(client, make_user, "PASTOR")
    sadaka = await funded(client, make_user, treasurer)
    huduma = await department(client, treasurer, "HUDUMA")

    made = await client.post(
        f"{API}/vouchers", json=voucher(sadaka, huduma, "1500"), headers=treasurer
    )
    assert made.status_code == 201, made.text
    pv = made.json()
    assert pv["status"] == "DRAFT"
    assert pv["pv_no"].startswith(f"PV-{TODAY.year}-")
    assert pv["allowed"] == ["void"]  # the treasurer neither approves nor posts a draft

    early = await act(client, treasurer, pv["id"], "post")
    assert (early.status_code, early.json()["code"]) == (409, "VOUCHER_STATE_INVALID")
    seen = (await client.get(f"{API}/vouchers/{pv['id']}", headers=pastor)).json()
    assert seen["allowed"] == ["approve"]
    approved = await act(client, pastor, pv["id"], "approve")
    assert approved.status_code == 200, approved.text
    assert approved.json()["approved_by_name"]
    posted = await act(client, treasurer, pv["id"], "post")
    assert posted.json()["status"] == "POSTED", posted.text

    register = await client.get(
        f"{API}/reports/expenditure",
        params={"from_date": TODAY.isoformat(), "to_date": TODAY.isoformat()},
        headers=treasurer,
    )
    body = register.json()
    assert pv["id"] in [v["id"] for v in body["vouchers"]]
    assert any(d["department_id"] == huduma for d in body["by_department"])
    assert Decimal(body["total"]) == sum(Decimal(d["amount"]) for d in body["by_department"])
    excel = await client.get(
        f"{API}/reports/expenditure",
        params={"from_date": TODAY.isoformat(), "to_date": TODAY.isoformat(), "format": "xlsx"},
        headers=treasurer,
    )
    assert excel.status_code == 200
    assert excel.content[:2] == b"PK"

    assert (await act(client, treasurer, pv["id"], "void", reason="")).status_code == 400
    voided = await act(client, treasurer, pv["id"], "void", reason="Bili iliingizwa mara mbili")
    assert voided.json()["status"] == "VOID"
    after = await client.get(
        f"{API}/reports/expenditure",
        params={"from_date": TODAY.isoformat(), "to_date": TODAY.isoformat()},
        headers=treasurer,
    )
    assert pv["id"] not in [v["id"] for v in after.json()["vouchers"]]

    audit = await client.get(
        f"{API}/audit-logs",
        params={"entity_type": "payment_voucher", "entity_id": pv["id"]},
        headers=pastor,
    )
    assert {"CREATE", "APPROVE", "POST", "VOID"} <= {e["action"] for e in audit.json()["items"]}


async def test_payment_rules(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER", "PASTOR")
    pastor = await as_user(client, make_user, "PASTOR")
    sadaka = await funded(client, make_user, treasurer)
    huduma = await department(client, treasurer, "HUDUMA")
    trust = await fund(client, treasurer, "C_SADAKA_58")

    async def refused(body: dict[str, Any]) -> str:
        response = await client.post(f"{API}/vouchers", json=body, headers=treasurer)
        assert response.status_code == 422, response.text
        return str(response.json()["code"])

    assert await refused(voucher(trust, huduma, "100")) == "FUND_NOT_LOCAL"
    tomorrow = date.fromordinal(TODAY.toordinal() + 1).isoformat()
    assert await refused(voucher(sadaka, huduma, "100", pv_date=tomorrow)) == "PV_DATE_IN_FUTURE"

    # Someone who prepared a voucher never approves it, even holding both permissions.
    own = (
        await client.post(f"{API}/vouchers", json=voucher(sadaka, huduma, "100"), headers=treasurer)
    ).json()
    assert "approve" not in own["allowed"]
    self_approve = await act(client, treasurer, own["id"], "approve")
    assert self_approve.json()["code"] == "SELF_APPROVAL_FORBIDDEN"

    # Posting needs the money in the fund.
    huge = (
        await client.post(
            f"{API}/vouchers", json=voucher(sadaka, huduma, "999999999999"), headers=treasurer
        )
    ).json()
    assert (await act(client, pastor, huge["id"], "approve")).status_code == 200
    short = await act(client, treasurer, huge["id"], "post")
    assert short.json()["code"] == "INSUFFICIENT_FUNDS"
    assert Decimal(short.json()["balance"]) >= Decimal("42000")
    for pv in (own, huge):  # leave nothing unposted in this month
        await act(client, treasurer, pv["id"], "void", reason="Imetengenezwa na jaribio")

    clerk = await as_user(client, make_user, "CLERK")
    assert (await client.get(f"{API}/vouchers", headers=clerk)).status_code == 403
    assert (
        await client.post(f"{API}/vouchers", json=voucher(sadaka, huduma, "1"), headers=pastor)
    ).status_code == 403


async def test_a_request_is_paid_received_and_retired(
    client: AsyncClient, make_user: MakeUser
) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    sadaka = await funded(client, make_user, treasurer)
    kwaya = await department(client, treasurer, "KWAYA")
    leader = await as_user(client, make_user, ("DEPT_LEADER", kwaya))
    elder = await as_user(client, make_user, ("ELDER", kwaya))
    pastor = await as_user(client, make_user, "PASTOR")
    rid = (await new_request(client, leader, kwaya, amount="20000"))["id"]
    assert (await step(client, elder, rid, "dept-approve", {})).status_code == 200
    assert (
        await step(client, treasurer, rid, "funds-check", {"available": True})
    ).status_code == 200
    assert (
        await step(client, pastor, rid, "final-approve", {"amount_approved": "15000"})
    ).status_code == 200

    pay = {"pv_date": TODAY.isoformat(), "fund_account_id": sadaka, "payment_method": "CASH"}
    too_much = await step(client, treasurer, rid, "disburse", {**pay, "amount": "15000.01"})
    assert too_much.json()["code"] == "DISBURSE_ABOVE_APPROVED"

    # A first voucher is voided before the money is received: the request is approved again.
    first = await step(client, treasurer, rid, "disburse", pay)
    assert first.status_code == 200, first.text
    assert (first.json()["status"], first.json()["amount_disbursed"]) == ("DISBURSED", "15000.00")
    first_pv = first.json()["voucher_id"]
    pv = (await client.get(f"{API}/vouchers/{first_pv}", headers=treasurer)).json()
    assert (pv["status"], pv["fund_request_id"], pv["amount"]) == ("APPROVED", rid, "15000.00")
    assert pv["approved_by_name"]  # the pastor's final approval approved it
    await act(client, treasurer, first_pv, "void", reason="Kiasi kilikosewa kwenye hati")
    again = (await client.get(f"{API}/fund-requests/{rid}", headers=treasurer)).json()
    assert again["status"] == "APPROVED"
    assert again["voucher_id"] is None

    second = await step(client, treasurer, rid, "disburse", {**pay, "amount": "12000"})
    second_pv = second.json()["voucher_id"]
    assert second_pv != first_pv
    assert (await act(client, treasurer, second_pv, "post")).json()["status"] == "POSTED"

    above = await step(client, leader, rid, "acknowledge", {"amount_received": "12000.01"})
    assert above.json()["code"] == "RECEIVED_ABOVE_DISBURSED"
    received = await step(client, leader, rid, "acknowledge", {"amount_received": "12000"})
    assert received.json()["status"] == "RECEIVED", received.text
    locked = await act(client, treasurer, second_pv, "void", reason="Tumebadilisha mawazo")
    assert locked.json()["code"] == "VOUCHER_RECEIVED"

    mismatch = await step(
        client, leader, rid, "retire", {"amount_spent": "10000", "amount_returned": "1000"}
    )
    assert mismatch.json()["code"] == "RETIRE_TOTAL_MISMATCH"
    retired = await step(
        client, leader, rid, "retire", {"amount_spent": "10000", "amount_returned": "2000"}
    )
    body = retired.json()
    assert (body["status"], body["amount_spent"], body["amount_returned"]) == (
        "RETIRED",
        "10000.00",
        "2000.00",
    )
    assert [a["step"] for a in body["actions"]][-4:] == [
        "DISBURSE",
        "DISBURSE",
        "RECEIVE",
        "RETIRE",
    ]
    assert body["context"] is None  # the applicant does not see the fund balances
    seen = (await client.get(f"{API}/fund-requests/{rid}", headers=treasurer)).json()
    assert Decimal(seen["context"]["department_spent"]) >= Decimal("10000")


async def test_closed_months_take_no_vouchers(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    admin = await as_user(client, make_user, "ADMIN")
    sadaka = await fund(client, treasurer, "L_SADAKA_42")
    huduma = await department(client, treasurer, "HUDUMA")
    months = (await client.get(f"{API}/periods", params={"year": 2025}, headers=treasurer)).json()
    clean = [p["month"] for p in months if p["readiness"] and p["readiness"]["ready"]]
    if not clean:
        pytest.skip("every month of 2025 holds unfinished test data")
    month = random.choice(clean)  # noqa: S311 - test data
    url = f"{API}/periods/2025/{month}"
    body = voucher(sadaka, huduma, "100", pv_date=date(2025, month, 10).isoformat())

    # A voucher still in draft keeps the month open until it is posted or voided.
    draft = (await client.post(f"{API}/vouchers", json=body, headers=treasurer)).json()
    blocked = await client.post(f"{url}/close", headers=treasurer)
    assert blocked.json()["code"] == "PERIOD_HAS_UNPOSTED_VOUCHERS"
    await act(client, treasurer, draft["id"], "void", reason="Imetengenezwa na jaribio")

    assert (await client.post(f"{url}/close", headers=treasurer)).status_code == 200
    try:
        closed = await client.post(f"{API}/vouchers", json=body, headers=treasurer)
        assert closed.json()["code"] == "PERIOD_CLOSED"
    finally:
        reopened = await client.post(
            f"{url}/reopen", json={"reason": "Jaribio la kufunga mwezi"}, headers=admin
        )
        assert reopened.status_code == 200, reopened.text
