"""Bank deposits and collected-vs-banked (step 8).

Deposits and batches are committed and the app account cannot delete them, so each test
uses SPECIAL batches on a random past date (no other run's batches on that date) and
its own bank accounts.
"""

import random
import uuid
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient

from tests.integration.conftest import MakeUser
from tests.integration.test_receipts_api import (
    API,
    Headers,
    as_user,
    new_batch,
    row,
    sadaka,
    save,
)

pytestmark = pytest.mark.integration


def random_day() -> date:
    return date(2001, 1, 1) + timedelta(days=random.randint(0, 8000))  # noqa: S311 - test data


async def checked_batch(
    client: AsyncClient,
    deacon: Headers,
    treasurer: Headers,
    on: date,
    amount: str,
    *,
    post: bool = True,
) -> dict[str, Any]:
    """A batch of one sadaka receipt (58% conference, 42% local), counted and verified."""
    category = await sadaka(client, treasurer)
    batch = await new_batch(client, deacon, week_ending_date=on.isoformat())
    assert (await save(client, deacon, batch["id"], [row(category, amount)])).status_code == 200
    url = f"{API}/batches/{batch['id']}"
    await client.put(f"{url}/cash-count", json={"cash_counted": amount}, headers=deacon)
    await client.post(f"{url}/submit", headers=deacon)
    verified = await client.post(f"{url}/verify", json={}, headers=treasurer)
    assert verified.json()["status"] == "VERIFIED", verified.text
    if post:
        await client.post(f"{url}/post", headers=treasurer)
    return batch


async def account(client: AsyncClient, treasurer: Headers, fund_type: str) -> int:
    body = {
        "name": f"Akaunti {uuid.uuid4().hex[:6]}",
        "institution": "Benki",
        "account_type": "BANK",
        "fund_type": fund_type,
    }
    response = await client.post(f"{API}/bank-accounts", json=body, headers=treasurer)
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


def deposit(account_id: int, on: date, parts: dict[int, str], **fields: Any) -> dict[str, Any]:
    total = sum((Decimal(a) for a in parts.values()), Decimal(0))
    return {
        "bank_account_id": account_id,
        "deposit_date": on.isoformat(),
        "amount": str(total),
        "batches": [{"batch_id": b, "amount": a} for b, a in parts.items()],
        **fields,
    }


async def test_deposit_link_report_and_void(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    assistant = await as_user(client, make_user, "ASST_TREASURER")
    deacon = await as_user(client, make_user, "HEAD_DEACON")
    pastor = await as_user(client, make_user, "PASTOR")
    clerk = await as_user(client, make_user, "CLERK")
    day = random_day()
    first = await checked_batch(client, deacon, treasurer, day, "10000")  # 5,800 / 4,200
    second = await checked_batch(client, deacon, treasurer, day, "5000", post=False)  # 2,900/2,100
    trust = await account(client, treasurer, "CONFERENCE")
    local = await account(client, treasurer, "LOCAL")
    later = day + timedelta(days=2)

    # The deposit form lists checked batches with trust money left to bank.
    open_ = await client.get(
        f"{API}/deposits/unbanked", params={"fund_type": "CONFERENCE"}, headers=assistant
    )
    assert {first["id"], second["id"]} <= {b["batch_id"] for b in open_.json()}

    slip = uuid.uuid4().hex[:10]
    body = deposit(trust, later, {first["id"]: "5800", second["id"]: "2000"}, slip_no=slip)
    made = await client.post(f"{API}/deposits", json=body, headers=assistant)
    assert made.status_code == 201, made.text
    dep = made.json()
    assert (dep["fund_type"], dep["amount"], dep["status"]) == ("CONFERENCE", "7800.00", "ACTIVE")
    assert [b["batch_id"] for b in dep["batches"]] == sorted([first["id"], second["id"]])

    # The same slip on the same account is refused; more than is left is refused.
    again = await client.post(f"{API}/deposits", json=body, headers=assistant)
    assert again.json()["code"] == "DEPOSIT_SLIP_TAKEN"
    too_much = await client.post(
        f"{API}/deposits", json=deposit(trust, later, {second["id"]: "901"}), headers=assistant
    )
    assert too_much.status_code == 422
    assert too_much.json()["code"] == "DEPOSIT_EXCEEDS_COLLECTED"
    assert (too_much.json()["batch_id"], too_much.json()["left"]) == (second["id"], "900.00")

    # Local money goes to a local account, apart from trust money.
    loc = await client.post(
        f"{API}/deposits", json=deposit(local, later, {first["id"]: "4200"}), headers=assistant
    )
    assert loc.status_code == 201, loc.text

    report = await client.get(
        f"{API}/banking/collected-vs-banked",
        params={"from_date": day.isoformat(), "to_date": day.isoformat()},
        headers=pastor,  # totals only: open to those who may see giving
    )
    assert report.status_code == 200, report.text
    data = report.json()
    rows = {r["batch_id"]: r for r in data["batches"]}
    assert rows[first["id"]]["conference"] == {
        "collected": "5800.00",
        "banked": "5800.00",
        "difference": "0.00",
    }
    assert rows[second["id"]]["conference"]["difference"] == "900.00"
    assert rows[second["id"]]["local"]["difference"] == "2100.00"
    assert data["conference"] == {
        "collected": "8700.00",
        "banked": "7800.00",
        "difference": "900.00",
    }
    assert data["local"]["banked"] == "4200.00"
    saturday = date.fromisoformat(data["weeks"][0]["week_ending_date"])
    assert saturday.weekday() == 5 and saturday >= day
    assert len(data["weeks"]) == 1

    # Voiding needs a reason and gives the money back to bank.
    void_url = f"{API}/deposits/{dep['id']}/void"
    assert (await client.post(void_url, json={"reason": "Kosa"}, headers=pastor)).status_code == 403
    voided = await client.post(void_url, json={"reason": "Slip ilikosewa"}, headers=assistant)
    assert voided.status_code == 200, voided.text
    assert (voided.json()["status"], voided.json()["void_reason"]) == ("VOID", "Slip ilikosewa")
    assert voided.json()["voided_by_name"]
    twice = await client.post(void_url, json={"reason": "Tena tena"}, headers=assistant)
    assert twice.json()["code"] == "DEPOSIT_ALREADY_VOID"
    after = await client.get(
        f"{API}/banking/collected-vs-banked",
        params={"from_date": day.isoformat(), "to_date": day.isoformat()},
        headers=treasurer,
    )
    assert after.json()["conference"]["banked"] == "0.00"
    reused = await client.post(f"{API}/deposits", json=body, headers=assistant)
    assert reused.status_code == 201, reused.text  # the voided slip number is free again

    listed = await client.get(
        f"{API}/deposits", params={"bank_account_id": trust}, headers=treasurer
    )
    assert [d["status"] for d in listed.json()["items"]] == ["ACTIVE", "VOID"]
    assert (await client.get(f"{API}/deposits", headers=clerk)).status_code == 403


async def test_deposit_rules(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    deacon = await as_user(client, make_user, "HEAD_DEACON")
    day = random_day()
    checked = await checked_batch(client, deacon, treasurer, day, "1000")
    category = await sadaka(client, treasurer)
    draft = await new_batch(client, deacon, week_ending_date=day.isoformat())
    await save(client, deacon, draft["id"], [row(category, "1000")])
    trust = await account(client, treasurer, "CONFERENCE")
    later = day + timedelta(days=1)

    async def refused(body: dict[str, Any]) -> str:
        response = await client.post(f"{API}/deposits", json=body, headers=treasurer)
        assert response.status_code in (404, 409, 422), response.text
        return str(response.json()["code"])

    assert await refused(deposit(trust, later, {draft["id"]: "100"})) == (
        "DEPOSIT_BATCH_NOT_VERIFIED"
    )
    before = day - timedelta(days=1)
    assert await refused(deposit(trust, before, {checked["id"]: "100"})) == (
        "DEPOSIT_BEFORE_COLLECTION"
    )
    future = date.today() + timedelta(days=3)
    assert await refused(deposit(trust, future, {checked["id"]: "100"})) == "DEPOSIT_DATE_FUTURE"
    mismatch = {**deposit(trust, later, {checked["id"]: "100"}), "amount": "200"}
    assert await refused(mismatch) == "DEPOSIT_TOTAL_MISMATCH"
    assert await refused(deposit(trust, later, {999_999_999: "100"})) == "BATCH_NOT_FOUND"

    inactive = await account(client, treasurer, "CONFERENCE")
    await client.patch(
        f"{API}/bank-accounts/{inactive}", json={"is_active": False}, headers=treasurer
    )
    assert await refused(deposit(inactive, later, {checked["id"]: "100"})) == (
        "BANK_ACCOUNT_INACTIVE"
    )

    wide = await client.get(
        f"{API}/banking/collected-vs-banked",
        params={"from_date": "2020-01-01", "to_date": "2022-01-01"},
        headers=treasurer,
    )
    assert wide.json()["code"] == "RANGE_INVALID"
