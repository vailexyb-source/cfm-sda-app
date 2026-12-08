"""Fund accounts, income categories, split-rule proposals and bank accounts (step 6).

The app account cannot delete these records, so every test makes its own categories and
funds with codes T_...; the seeded ones (e.g. the 58/42 split) are only read.
"""

import uuid
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.integration.conftest import MakeUser, bearer, login

pytestmark = pytest.mark.integration

API = "/api/v1"
Headers = dict[str, str]


def code() -> str:
    return f"T_{uuid.uuid4().hex[:10].upper()}"


async def as_user(client: AsyncClient, make_user: MakeUser, *roles: str) -> Headers:
    # Treasurer and pastor roles require MFA (Security §3).
    return bearer(await login(client, await make_user(*roles, mfa=True)))


async def new_fund(client: AsyncClient, treasurer: Headers, **fields: Any) -> dict[str, Any]:
    body = {"code": code(), "name_sw": "Mfuko", "name_en": "Fund", "fund_type": "LOCAL", **fields}
    response = await client.post(f"{API}/fund-accounts", json=body, headers=treasurer)
    assert response.status_code == 201, response.text
    return dict(response.json())


async def new_category(client: AsyncClient, treasurer: Headers) -> dict[str, Any]:
    body = {"code": code(), "name_sw": "Sadaka", "name_en": "Offering", "grid_group": "LOCAL"}
    response = await client.post(f"{API}/income-categories", json=body, headers=treasurer)
    assert response.status_code == 201, response.text
    return dict(response.json())


def split(*parts: tuple[int, str, bool]) -> list[dict[str, Any]]:
    return [
        {"fund_account_id": fund, "percentage": pct, "receives_remainder": rest}
        for fund, pct, rest in parts
    ]


async def propose(
    client: AsyncClient,
    treasurer: Headers,
    category_id: int,
    lines: list[dict[str, Any]],
    effective_from: date,
) -> Any:
    return await client.post(
        f"{API}/income-categories/{category_id}/allocation-rule-proposals",
        json={"effective_from": effective_from.isoformat(), "reason": "Majaribio", "lines": lines},
        headers=treasurer,
    )


# --- Reading and permissions -----------------------------------------------------------


async def test_anyone_signed_in_reads_categories_with_their_current_split(
    client: AsyncClient, make_user: MakeUser
) -> None:
    clerk = bearer(await login(client, await make_user("CLERK")))
    categories = (await client.get(f"{API}/income-categories", headers=clerk)).json()
    sadaka = next(c for c in categories if c["code"] == "SADAKA_PAMOJA")
    shares = {
        r["fund_code"]: (Decimal(r["percentage"]), r["receives_remainder"])
        for r in sadaka["current_rules"]
    }
    assert shares == {
        "C_SADAKA_58": (Decimal("58.00"), False),
        "L_SADAKA_42": (Decimal("42.00"), True),
    }
    funds = (await client.get(f"{API}/fund-accounts", headers=clerk)).json()
    assert any(f["code"] == "C_ZAKA" and f["fund_type"] == "CONFERENCE" for f in funds)

    body = {"code": code(), "name_sw": "X", "name_en": "X", "fund_type": "LOCAL"}
    assert (await client.post(f"{API}/fund-accounts", json=body, headers=clerk)).status_code == 403
    assert (await client.get(f"{API}/bank-accounts", headers=clerk)).status_code == 403
    proposals = await client.get(f"{API}/allocation-rule-proposals", headers=clerk)
    assert proposals.status_code == 403


async def test_fund_accounts_and_their_departments(
    client: AsyncClient, make_user: MakeUser
) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    departments = (await client.get(f"{API}/departments", headers=treasurer)).json()
    kwaya = next(d["id"] for d in departments if d["code"] == "KWAYA")

    fund = await new_fund(client, treasurer, department_id=kwaya)
    assert fund["department_id"] == kwaya
    again = {"code": fund["code"], "name_sw": "Y", "name_en": "Y", "fund_type": "LOCAL"}
    duplicate = await client.post(f"{API}/fund-accounts", json=again, headers=treasurer)
    assert duplicate.json()["code"] == "FUND_CODE_TAKEN"

    conference = {**again, "code": code(), "fund_type": "CONFERENCE", "department_id": kwaya}
    refused = await client.post(f"{API}/fund-accounts", json=conference, headers=treasurer)
    assert refused.json()["code"] == "DEPARTMENT_ON_CONFERENCE_FUND"

    cleared = await client.patch(
        f"{API}/fund-accounts/{fund['id']}",
        json={"department_id": None, "name_en": "Choir fund"},
        headers=treasurer,
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["department_id"] is None
    assert cleared.json()["name_en"] == "Choir fund"


# --- Split changes ---------------------------------------------------------------------


async def test_split_change_needs_pastor_approval_and_keeps_history(
    client: AsyncClient, make_user: MakeUser
) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    pastor = await as_user(client, make_user, "PASTOR")
    category = await new_category(client, treasurer)
    assert category["current_rules"] == []
    a = (await new_fund(client, treasurer))["id"]
    b = (await new_fund(client, treasurer))["id"]
    start = date.today() - timedelta(days=60)

    bad = await propose(
        client, treasurer, category["id"], split((a, "60", False), (b, "30", True)), start
    )
    assert bad.status_code == 422
    assert bad.json()["code"] == "RULES_NOT_100"
    two_rest = split((a, "60", True), (b, "40", True))
    assert (await propose(client, treasurer, category["id"], two_rest, start)).json()["code"] == (
        "REMAINDER_RULE_COUNT"
    )

    first = await propose(
        client, treasurer, category["id"], split((a, "60", False), (b, "40", True)), start
    )
    assert first.status_code == 201, first.text
    proposal = first.json()
    assert proposal["status"] == "PENDING"
    assert [line["percentage"] for line in proposal["lines"]] == ["60.00", "40.00"]
    again = await propose(client, treasurer, category["id"], split((a, "100", True)), start)
    assert again.json()["code"] == "PROPOSAL_PENDING"

    pending = (await client.get(f"{API}/allocation-rule-proposals", headers=pastor)).json()
    assert proposal["id"] in [p["id"] for p in pending]
    url = f"{API}/allocation-rule-proposals/{proposal['id']}"
    assert (await client.post(f"{url}/approve", json={}, headers=treasurer)).status_code == 403
    approved = await client.post(f"{url}/approve", json={"note": "Sawa"}, headers=pastor)
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"
    assert approved.json()["decided_by_name"]
    assert (await client.post(f"{url}/approve", json={}, headers=pastor)).json()["code"] == (
        "PROPOSAL_NOT_PENDING"
    )

    listed = (await client.get(f"{API}/income-categories", headers=treasurer)).json()
    current = next(c for c in listed if c["id"] == category["id"])["current_rules"]
    assert {r["fund_account_id"]: r["percentage"] for r in current} == {a: "60.00", b: "40.00"}

    # A later change may not start on or before the current split's start.
    same_day = await propose(client, treasurer, category["id"], split((a, "100", True)), start)
    assert same_day.json()["code"] == "EFFECTIVE_FROM_NOT_AFTER_CURRENT"

    later = start + timedelta(days=30)
    second = (
        await propose(client, treasurer, category["id"], split((a, "100", True)), later)
    ).json()
    second_url = f"{API}/allocation-rule-proposals/{second['id']}"
    assert (await client.post(f"{second_url}/approve", json={}, headers=pastor)).status_code == 200

    history = (
        await client.get(
            f"{API}/income-categories/{category['id']}/allocation-rules", headers=pastor
        )
    ).json()
    periods = sorted(
        (r["effective_from"], r["effective_to"], r["fund_account_id"], r["percentage"])
        for r in history["rules"]
    )
    day_before = (later - timedelta(days=1)).isoformat()
    assert periods == [
        (start.isoformat(), day_before, a, "60.00"),
        (start.isoformat(), day_before, b, "40.00"),
        (later.isoformat(), None, a, "100.00"),
    ]
    assert [p["status"] for p in history["proposals"]] == ["APPROVED", "APPROVED"]

    # The fund in the current split cannot be retired; the one no longer used can.
    retire_a = await client.patch(
        f"{API}/fund-accounts/{a}", json={"is_active": False}, headers=treasurer
    )
    assert retire_a.json()["code"] == "FUND_IN_USE"
    retire_b = await client.patch(
        f"{API}/fund-accounts/{b}", json={"is_active": False}, headers=treasurer
    )
    assert retire_b.status_code == 200


async def test_the_proposer_cannot_approve_and_rejection_needs_a_note(
    client: AsyncClient, make_user: MakeUser
) -> None:
    both = await as_user(client, make_user, "TREASURER", "PASTOR")
    pastor = await as_user(client, make_user, "PASTOR")
    treasurer = await as_user(client, make_user, "TREASURER")
    category = await new_category(client, both)
    fund = (await new_fund(client, both))["id"]
    proposal = (
        await propose(client, both, category["id"], split((fund, "100", True)), date.today())
    ).json()
    url = f"{API}/allocation-rule-proposals/{proposal['id']}"

    own = await client.post(f"{url}/approve", json={}, headers=both)
    assert own.json()["code"] == "PROPOSER_CANNOT_DECIDE"
    no_note = await client.post(f"{url}/reject", json={}, headers=pastor)
    assert no_note.json()["code"] == "VALIDATION_ERROR"
    rejected = await client.post(
        f"{url}/reject", json={"note": "Asilimia si sahihi"}, headers=pastor
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "REJECTED"

    # After a rejection a new proposal is allowed; the treasurer may withdraw it.
    retry = (
        await propose(client, treasurer, category["id"], split((fund, "100", True)), date.today())
    ).json()
    cancelled = await client.post(
        f"{API}/allocation-rule-proposals/{retry['id']}/cancel", json={}, headers=treasurer
    )
    assert cancelled.json()["status"] == "CANCELLED"
    listed = (await client.get(f"{API}/income-categories", headers=treasurer)).json()
    assert next(c for c in listed if c["id"] == category["id"])["current_rules"] == []


async def test_a_split_cannot_start_before_existing_receipts(
    client: AsyncClient, make_user: MakeUser, engine: AsyncEngine
) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    pastor = await as_user(client, make_user, "PASTOR")
    category = await new_category(client, treasurer)
    fund = (await new_fund(client, treasurer))["id"]
    start = date.today() - timedelta(days=90)
    first = (
        await propose(client, treasurer, category["id"], split((fund, "100", True)), start)
    ).json()
    url = f"{API}/allocation-rule-proposals/{first['id']}/approve"
    assert (await client.post(url, json={}, headers=pastor)).status_code == 200

    week = start + timedelta(days=14)
    async with engine.begin() as conn:
        user_id = (await conn.execute(text("SELECT id FROM users LIMIT 1"))).scalar_one()
        batch = await conn.execute(
            text("INSERT INTO collection_batches (week_ending_date, prepared_by) VALUES (:w, :u)"),
            {"w": week, "u": user_id},
        )
        receipt = await conn.execute(
            text(
                "INSERT INTO receipts (batch_id, receipt_no, line_no, giver_type, giver_name,"
                " created_by) VALUES (:b, :n, 1, 'ANONYMOUS', 'Sanduku', :u)"
            ),
            {"b": batch.lastrowid, "n": code(), "u": user_id},
        )
        await conn.execute(
            text(
                "INSERT INTO receipt_lines (receipt_id, income_category_id, amount)"
                " VALUES (:r, :c, 1000)"
            ),
            {"r": receipt.lastrowid, "c": category["id"]},
        )

    early = await propose(client, treasurer, category["id"], split((fund, "100", True)), week)
    assert early.json()["code"] == "EFFECTIVE_FROM_BEFORE_RECEIPTS"
    after = week + timedelta(days=1)
    assert (
        await propose(client, treasurer, category["id"], split((fund, "100", True)), after)
    ).status_code == 201


# --- Bank accounts ---------------------------------------------------------------------


async def test_bank_accounts_store_only_the_last_four_digits(
    client: AsyncClient, make_user: MakeUser
) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    assistant = await as_user(client, make_user, "ASST_TREASURER")
    body = {
        "name": f"Akaunti {uuid.uuid4().hex[:6]}",
        "institution": "Benki",
        "account_type": "BANK",
        "account_no_last4": "0152001234",
        "fund_type": "LOCAL",
    }
    too_long = await client.post(f"{API}/bank-accounts", json=body, headers=treasurer)
    assert too_long.json()["code"] == "VALIDATION_ERROR"
    created = await client.post(
        f"{API}/bank-accounts", json={**body, "account_no_last4": "1234"}, headers=treasurer
    )
    assert created.status_code == 201, created.text
    account = created.json()

    # Deposits need the list (banking.manage), but only finance.config changes it.
    listed = (await client.get(f"{API}/bank-accounts", headers=assistant)).json()
    assert account["id"] in [a["id"] for a in listed]
    url = f"{API}/bank-accounts/{account['id']}"
    assert (
        await client.patch(url, json={"is_active": False}, headers=assistant)
    ).status_code == 403
    retired = await client.patch(url, json={"is_active": False}, headers=treasurer)
    assert retired.json()["is_active"] is False
    active = (await client.get(f"{API}/bank-accounts", headers=treasurer)).json()
    assert account["id"] not in [a["id"] for a in active]
