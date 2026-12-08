"""Weekly receipt entry and the batch workflow (step 7).

Batches and receipts are committed and the app account cannot delete posted data, so
tests use SPECIAL batches (no one-per-date rule), random past Saturdays for Sabbath
batches and random receipt numbers. Giver names are made up.
"""

import random
import uuid
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient

from tests.integration.conftest import MakeUser, bearer, login

pytestmark = pytest.mark.integration

API = "/api/v1"
Headers = dict[str, str]
YESTERDAY = date.today() - timedelta(days=1)


async def as_user(client: AsyncClient, make_user: MakeUser, *roles: str) -> Headers:
    return bearer(await login(client, await make_user(*roles, mfa=True)))


def number() -> str:
    """A receipt-book number no other test run uses."""
    return str(random.randint(100_000_000, 999_999_999))  # noqa: S311 - test data


def past_saturday() -> date:
    return date(2000, 1, 1) + timedelta(weeks=random.randint(0, 1300))  # noqa: S311


async def sadaka(client: AsyncClient, headers: Headers) -> int:
    """The seeded combined offering, split 58% conference / 42% local."""
    categories = (await client.get(f"{API}/income-categories", headers=headers)).json()
    return int(next(c["id"] for c in categories if c["code"] == "SADAKA_PAMOJA"))


async def new_batch(client: AsyncClient, headers: Headers, **fields: Any) -> dict[str, Any]:
    body = {"week_ending_date": YESTERDAY.isoformat(), "batch_type": "SPECIAL", **fields}
    response = await client.post(f"{API}/batches", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return dict(response.json())


async def new_member(client: AsyncClient, make_user: MakeUser) -> tuple[dict[str, Any], Headers]:
    clerk = await as_user(client, make_user, "CLERK")
    body = {
        "first_name": f"Neema{uuid.uuid4().hex[:6]}",
        "last_name": "Kisanga",
        "gender": "F",
    }
    response = await client.post(f"{API}/members", json=body, headers=clerk)
    assert response.status_code == 201, response.text
    return dict(response.json()), clerk


def row(category: int, amount: str, **fields: Any) -> dict[str, Any]:
    return {"giver_type": "ANONYMOUS", "lines": {str(category): amount}, **fields}


async def save(
    client: AsyncClient, headers: Headers, batch_id: int, rows: list[dict[str, Any]]
) -> Any:
    return await client.put(
        f"{API}/batches/{batch_id}/receipts", json={"rows": rows}, headers=headers
    )


# --- The whole week ---------------------------------------------------------------------


async def test_enter_count_check_post_and_void(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    deacon = await as_user(client, make_user, "HEAD_DEACON")
    category = await sadaka(client, treasurer)
    member, _ = await new_member(client, make_user)
    batch = await new_batch(client, deacon, description="Kambi ya vijana")
    assert batch["status"] == "DRAFT"
    assert any(c["id"] == category for c in batch["categories"])

    given_no = number()
    saved = await save(
        client,
        deacon,
        batch["id"],
        [
            row(category, "10000", giver_type="MEMBER", member_id=member["id"]),
            row(
                category, "5000", giver_type="VISITOR", giver_name="Mgeni Juma", receipt_no=given_no
            ),
            row(category, "3333.33", payment_method="MOBILE_MONEY", payment_ref="QX12"),
        ],
    )
    assert saved.status_code == 200, saved.text
    detail = saved.json()
    receipts = detail["receipts"]
    assert [r["line_no"] for r in receipts] == [1, 2, 3]
    assert receipts[0]["giver_name"] == f"{member['first_name']} Kisanga"
    assert receipts[1]["receipt_no"] == given_no
    assert receipts[0]["receipt_no"].startswith("A-")  # from the receipt sequence
    assert receipts[2]["giver_name"] == "Sadaka isiyo na jina"
    # 58% to the conference, the local fund takes the remainder (no cent is lost).
    assert Decimal(receipts[0]["conference_total"]) == Decimal("5800.00")
    assert Decimal(receipts[0]["local_total"]) == Decimal("4200.00")
    third = receipts[2]
    assert Decimal(third["conference_total"]) + Decimal(third["local_total"]) == Decimal("3333.33")
    totals = detail["totals"]
    assert (totals["receipts"], Decimal(totals["total"])) == (3, Decimal("18333.33"))
    assert Decimal(totals["cash"]) == Decimal("15000.00")
    assert Decimal(totals["by_category"][str(category)]) == Decimal("18333.33")
    assert totals["difference"] is None

    # Saving again keeps the numbers of saved rows and removes the rows left out.
    first, second = receipts[0], receipts[1]
    resaved = await save(
        client,
        deacon,
        batch["id"],
        [
            {
                **row(category, "10000", giver_type="MEMBER", member_id=member["id"]),
                "id": first["id"],
            },
            {
                **row(category, "6000", giver_type="VISITOR", giver_name="Mgeni Juma"),
                "id": second["id"],
            },
        ],
    )
    assert resaved.status_code == 200, resaved.text
    again = resaved.json()["receipts"]
    assert [r["receipt_no"] for r in again] == [first["receipt_no"], given_no]
    assert resaved.json()["totals"]["total"] == "16000.00"

    # Cash counted by denomination: 15 notes of 1,000 = 15,000 against 16,000 of cash receipts.
    counted = await client.put(
        f"{API}/batches/{batch['id']}/cash-count",
        json={"count_details": {"1000": 15, "500": 0}},
        headers=deacon,
    )
    assert counted.status_code == 200, counted.text
    assert counted.json()["count_details"] == {"1000": 15}
    assert Decimal(counted.json()["totals"]["difference"]) == Decimal("-1000.00")
    mismatch = await client.put(
        f"{API}/batches/{batch['id']}/cash-count",
        json={"count_details": {"1000": 15}, "cash_counted": "16000"},
        headers=deacon,
    )
    assert mismatch.json()["code"] == "CASH_COUNT_MISMATCH"

    submitted = await client.post(f"{API}/batches/{batch['id']}/submit", headers=deacon)
    assert submitted.json()["status"] == "SUBMITTED"
    locked = await save(client, deacon, batch["id"], [row(category, "1")])
    assert (locked.status_code, locked.json()["code"]) == (409, "BATCH_NOT_EDITABLE")

    verify_url = f"{API}/batches/{batch['id']}/verify"
    own = await client.post(verify_url, json={}, headers=deacon)
    assert own.json()["code"] == "PREPARER_CANNOT_VERIFY"
    unexplained = await client.post(verify_url, json={}, headers=treasurer)
    assert unexplained.json()["code"] == "CASH_DIFFERENCE_NEEDS_NOTE"
    early = await client.post(f"{API}/batches/{batch['id']}/post", headers=treasurer)
    assert early.json()["code"] == "BATCH_NOT_VERIFIED"
    verified = await client.post(
        verify_url, json={"note": "Shilingi 1,000 ilikuwa M-Pesa"}, headers=treasurer
    )
    assert verified.status_code == 200, verified.text
    assert verified.json()["status"] == "VERIFIED"

    posted = await client.post(f"{API}/batches/{batch['id']}/post", headers=treasurer)
    assert posted.json()["status"] == "POSTED"

    void_url = f"{API}/receipts/{second['id']}/void"
    refused = await client.post(void_url, json={"reason": "Kosa"}, headers=deacon)
    assert refused.status_code == 403
    voided = await client.post(
        void_url, json={"reason": "Imeandikwa mara mbili"}, headers=treasurer
    )
    assert voided.status_code == 200, voided.text
    after = voided.json()
    assert after["receipts"][1]["status"] == "VOID"
    assert after["receipts"][1]["void_reason"] == "Imeandikwa mara mbili"
    assert after["totals"]["total"] == "10000.00"  # void receipts drop out of the totals
    twice = await client.post(void_url, json={"reason": "Tena"}, headers=treasurer)
    assert twice.json()["code"] == "RECEIPT_ALREADY_VOID"


async def test_rejected_batch_goes_back_for_correction(
    client: AsyncClient, make_user: MakeUser
) -> None:
    clerk_of_money = await as_user(client, make_user, "ASST_TREASURER")
    deacon = await as_user(client, make_user, "HEAD_DEACON")
    category = await sadaka(client, deacon)
    batch = await new_batch(client, clerk_of_money)
    empty = await client.post(f"{API}/batches/{batch['id']}/submit", headers=clerk_of_money)
    assert empty.json()["code"] == "BATCH_EMPTY"
    assert (await save(client, clerk_of_money, batch["id"], [row(category, "2000")])).is_success
    await client.post(f"{API}/batches/{batch['id']}/submit", headers=clerk_of_money)

    # The assistant treasurer enters receipts but does not verify.
    cannot = await client.post(
        f"{API}/batches/{batch['id']}/verify", json={}, headers=clerk_of_money
    )
    assert cannot.status_code == 403
    no_reason = await client.post(
        f"{API}/batches/{batch['id']}/reject", json={"reason": ""}, headers=deacon
    )
    assert no_reason.status_code == 400
    rejected = await client.post(
        f"{API}/batches/{batch['id']}/reject", json={"reason": "Kiasi cha safu 1"}, headers=deacon
    )
    assert rejected.json()["status"] == "REJECTED"
    assert rejected.json()["rejection_reason"] == "Kiasi cha safu 1"
    fixed = await save(client, clerk_of_money, batch["id"], [row(category, "2500")])
    assert fixed.status_code == 200, fixed.text
    resubmitted = await client.post(f"{API}/batches/{batch['id']}/submit", headers=clerk_of_money)
    assert (resubmitted.json()["status"], resubmitted.json()["rejection_reason"]) == (
        "SUBMITTED",
        None,
    )
    uncounted = await client.post(f"{API}/batches/{batch['id']}/verify", json={}, headers=deacon)
    assert uncounted.json()["code"] == "CASH_NOT_COUNTED"
    await client.put(
        f"{API}/batches/{batch['id']}/cash-count", json={"cash_counted": "2500"}, headers=deacon
    )
    verified = await client.post(f"{API}/batches/{batch['id']}/verify", json={}, headers=deacon)
    assert verified.json()["status"] == "VERIFIED"
    fixed_count = await client.put(
        f"{API}/batches/{batch['id']}/cash-count", json={"cash_counted": "1"}, headers=deacon
    )
    assert fixed_count.json()["code"] == "BATCH_NOT_EDITABLE"


# --- Batch dates ------------------------------------------------------------------------


async def test_sabbath_batches(client: AsyncClient, make_user: MakeUser) -> None:
    deacon = await as_user(client, make_user, "HEAD_DEACON")
    friday = past_saturday() - timedelta(days=1)
    not_saturday = await client.post(
        f"{API}/batches", json={"week_ending_date": friday.isoformat()}, headers=deacon
    )
    assert not_saturday.json()["code"] == "NOT_A_SABBATH"
    future = await client.post(
        f"{API}/batches",
        json={"week_ending_date": (date.today() + timedelta(days=8)).isoformat()},
        headers=deacon,
    )
    assert future.json()["code"] == "BATCH_DATE_IN_FUTURE"

    saturday = past_saturday()
    first = await client.post(
        f"{API}/batches", json={"week_ending_date": saturday.isoformat()}, headers=deacon
    )
    if first.status_code == 409:  # an earlier run drew the same Saturday
        pytest.skip("Saturday already used")
    assert first.json()["batch_type"] == "SABBATH"
    second = await client.post(
        f"{API}/batches", json={"week_ending_date": saturday.isoformat()}, headers=deacon
    )
    assert (second.status_code, second.json()["code"]) == (409, "SABBATH_BATCH_EXISTS")

    category = await sadaka(client, deacon)
    await save(client, deacon, first.json()["id"], [row(category, "100")])
    moved = await client.patch(
        f"{API}/batches/{first.json()['id']}",
        json={"week_ending_date": (saturday - timedelta(weeks=1)).isoformat()},
        headers=deacon,
    )
    assert moved.json()["code"] == "BATCH_HAS_RECEIPTS"
    renamed = await client.patch(
        f"{API}/batches/{first.json()['id']}",
        json={"description": "Sabato ya familia"},
        headers=deacon,
    )
    assert renamed.json()["description"] == "Sabato ya familia"


# --- Grid rules -------------------------------------------------------------------------


async def test_grid_errors_name_the_row(client: AsyncClient, make_user: MakeUser) -> None:
    deacon = await as_user(client, make_user, "HEAD_DEACON")
    treasurer = await as_user(client, make_user, "TREASURER")
    category = await sadaka(client, deacon)
    batch = await new_batch(client, deacon)

    async def error(rows: list[dict[str, Any]]) -> tuple[str, int | None]:
        response = await save(client, deacon, batch["id"], rows)
        assert response.status_code in (409, 422), response.text
        body = response.json()
        return body["code"], body.get("row")

    ok = row(category, "100")
    assert await error([ok, row(category, "0")]) == ("ROW_EMPTY", 2)
    assert await error([ok, {**ok, "giver_type": "MEMBER"}]) == ("GIVER_REQUIRED", 2)
    assert await error([{**ok, "giver_type": "VISITOR"}]) == ("GIVER_NAME_REQUIRED", 1)
    same = number()
    assert await error([{**ok, "receipt_no": same}, ok, {**ok, "receipt_no": same}]) == (
        "RECEIPT_NO_DUPLICATE",
        3,
    )
    assert await error([{**ok, "id": 999_999_999}]) == ("RECEIPT_NOT_IN_BATCH", 1)

    # A category without a split in effect cannot be split.
    unsplit = await client.post(
        f"{API}/income-categories",
        json={
            "code": f"T_{uuid.uuid4().hex[:10].upper()}",
            "name_sw": "Sadaka",
            "name_en": "Offering",
            "grid_group": "LOCAL",
        },
        headers=treasurer,
    )
    response = await save(client, deacon, batch["id"], [ok, row(unsplit.json()["id"], "50")])
    assert (response.json()["code"], response.json()["row"]) == ("NO_RULES", 2)
    assert response.json()["category_id"] == unsplit.json()["id"]

    # A number already used in another batch.
    taken = number()
    other = await new_batch(client, deacon)
    assert (await save(client, deacon, other["id"], [{**ok, "receipt_no": taken}])).is_success
    assert await error([ok, {**ok, "receipt_no": taken}]) == ("RECEIPT_NO_TAKEN", 2)
    check = await client.get(f"{API}/receipts/check-number", params={"no": taken}, headers=deacon)
    assert check.json() == {"taken": True, "batch_id": other["id"]}

    # Nothing was saved by the failed attempts.
    detail = await client.get(f"{API}/batches/{batch['id']}", headers=deacon)
    assert detail.json()["receipts"] == []

    bad_amount = await save(client, deacon, batch["id"], [row(category, "10.001")])
    assert bad_amount.status_code == 400


async def test_members_who_left_cannot_be_chosen(client: AsyncClient, make_user: MakeUser) -> None:
    deacon = await as_user(client, make_user, "HEAD_DEACON")
    category = await sadaka(client, deacon)
    member, clerk = await new_member(client, make_user)
    batch = await new_batch(client, deacon)
    giving = row(category, "500", giver_type="MEMBER", member_id=member["id"])
    saved = await save(client, deacon, batch["id"], [giving])
    assert saved.status_code == 200, saved.text

    found = await client.get(
        f"{API}/receipts/givers", params={"q": member["first_name"]}, headers=deacon
    )
    assert [g["id"] for g in found.json() if g["giver_type"] == "MEMBER"] == [member["id"]]

    removed = await client.post(
        f"{API}/members/{member['id']}/status",
        json={
            "status": "REMOVED",
            "effective_date": date.today().isoformat(),
            "reason": "Ameondolewa kwa ombi lake",
        },
        headers=clerk,
    )
    assert removed.status_code == 200, removed.text
    gone = await client.get(
        f"{API}/receipts/givers", params={"q": member["first_name"]}, headers=deacon
    )
    assert [g for g in gone.json() if g["giver_type"] == "MEMBER"] == []

    # Their saved receipt stays; a new one cannot name them (BRL-09).
    kept = {**giving, "id": saved.json()["receipts"][0]["id"]}
    assert (await save(client, deacon, batch["id"], [kept])).status_code == 200
    refused = await save(client, deacon, batch["id"], [kept, giving])
    assert (refused.json()["code"], refused.json()["row"]) == ("MEMBER_NOT_ELIGIBLE", 2)


async def test_receipt_book_gaps(client: AsyncClient, make_user: MakeUser) -> None:
    deacon = await as_user(client, make_user, "HEAD_DEACON")
    category = await sadaka(client, deacon)
    batch = await new_batch(client, deacon)
    start = random.randint(100_000_000, 999_999_000)  # noqa: S311
    rows = [row(category, "100", receipt_no=str(start + n)) for n in (1, 3)]
    assert (await save(client, deacon, batch["id"], rows)).is_success
    gaps = await client.get(
        f"{API}/receipts/number-gaps",
        params={"from_no": start, "to_no": start + 4},
        headers=deacon,
    )
    assert gaps.json() == {
        "from_no": start,
        "to_no": start + 4,
        "used": 2,
        "missing": [start, start + 2, start + 4],
    }
    too_wide = await client.get(
        f"{API}/receipts/number-gaps", params={"from_no": 1, "to_no": 50_000}, headers=deacon
    )
    assert too_wide.json()["code"] == "RANGE_INVALID"


# --- Who may do what --------------------------------------------------------------------


async def test_permissions(client: AsyncClient, make_user: MakeUser) -> None:
    deacon = await as_user(client, make_user, "HEAD_DEACON")
    clerk = await as_user(client, make_user, "CLERK")
    auditor = await as_user(client, make_user, "AUDITOR")
    batch = await new_batch(client, deacon)

    assert (await client.get(f"{API}/batches", headers=clerk)).status_code == 403
    assert (await client.get(f"{API}/batches/{batch['id']}", headers=clerk)).status_code == 403
    listed = await client.get(f"{API}/batches", params={"status": "DRAFT"}, headers=auditor)
    assert listed.status_code == 200
    assert all(b["status"] == "DRAFT" for b in listed.json()["items"])
    assert (await client.post(f"{API}/batches", json={}, headers=auditor)).status_code == 403
    assert (
        await client.get(f"{API}/receipts/givers", params={"q": "ab"}, headers=auditor)
    ).status_code == 403
    missing = await client.get(f"{API}/batches/999999999", headers=deacon)
    assert (missing.status_code, missing.json()["code"]) == (404, "BATCH_NOT_FOUND")
