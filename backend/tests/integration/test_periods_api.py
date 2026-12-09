"""Month close and reopen (step 11, BR-PRD-01, BR-PRD-02).

Closed months stay closed in the shared test database (the app account cannot delete
periods), and other tests write batches on dates up to the end of 2024 and in the current
month. So these tests use a random month of 2025 and reopen it at the end.
"""

import random
from datetime import date, timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from app.core.clock import church_today
from tests.integration.conftest import MakeUser
from tests.integration.test_banking_api import account, checked_batch, deposit
from tests.integration.test_receipts_api import API, Headers, as_user

pytestmark = pytest.mark.integration

YEAR = 2025


def mid_month_saturday(month: int) -> date:
    """A Saturday from the 8th to the 14th: its week and the next day stay in the month."""
    day = date(YEAR, month, 8)
    return day + timedelta(days=(5 - day.weekday()) % 7)


async def period(client: AsyncClient, headers: Headers, month: int) -> dict[str, Any]:
    response = await client.get(f"{API}/periods", params={"year": YEAR}, headers=headers)
    assert response.status_code == 200, response.text
    months = response.json()
    assert [p["month"] for p in months] == list(range(1, 13))
    return dict(months[month - 1])


async def test_close_needs_posted_and_banked_then_blocks_writes(
    client: AsyncClient, make_user: MakeUser
) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    deacon = await as_user(client, make_user, "HEAD_DEACON")
    admin = await as_user(client, make_user, "ADMIN")
    clerk = await as_user(client, make_user, "CLERK")
    # A month no earlier run left unfinished work in (a failed run may have).
    months = (await client.get(f"{API}/periods", params={"year": YEAR}, headers=treasurer)).json()
    clean = [p["month"] for p in months if p["readiness"] and p["readiness"]["ready"]]
    if not clean:
        pytest.skip("every month of the test year holds unfinished test data")
    month = random.choice(clean)  # noqa: S311 - test data
    url = f"{API}/periods/{YEAR}/{month}"

    saturday = mid_month_saturday(month)
    batch = await checked_batch(client, deacon, treasurer, saturday, "10000", post=False)
    before = await period(client, treasurer, month)
    assert before["status"] == "OPEN"
    assert before["readiness"]["ended"] is True
    assert before["readiness"]["unposted_batches"] >= 1
    assert before["readiness"]["ready"] is False

    refused = await client.post(f"{url}/close", headers=treasurer)
    assert (refused.status_code, refused.json()["code"]) == (422, "PERIOD_HAS_UNPOSTED")

    await client.post(f"{API}/batches/{batch['id']}/post", headers=treasurer)
    refused = await client.post(f"{url}/close", headers=treasurer)
    assert refused.json()["code"] == "PERIOD_HAS_UNBANKED"
    assert refused.json()["unbanked_conference"] == "5800.00"

    sunday = saturday + timedelta(days=1)
    trust = await account(client, treasurer, "CONFERENCE")
    local = await account(client, treasurer, "LOCAL")
    banked_trust = await client.post(
        f"{API}/deposits", json=deposit(trust, sunday, {batch["id"]: "5800"}), headers=treasurer
    )
    assert banked_trust.status_code == 201, banked_trust.text
    banked_local = await client.post(
        f"{API}/deposits", json=deposit(local, sunday, {batch["id"]: "4200"}), headers=treasurer
    )
    assert banked_local.status_code == 201, banked_local.text
    assert (await period(client, treasurer, month))["readiness"]["ready"] is True

    assert (await client.post(f"{url}/close", headers=clerk)).status_code == 403
    closed = await client.post(f"{url}/close", headers=treasurer)
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "CLOSED"
    assert closed.json()["closed_by_name"]
    assert closed.json()["readiness"] is None
    again = await client.post(f"{url}/close", headers=treasurer)
    assert (again.status_code, again.json()["code"]) == (409, "PERIOD_ALREADY_CLOSED")

    # Nothing of the month can be added or changed any more.
    receipt_id = (await client.get(f"{API}/batches/{batch['id']}", headers=treasurer)).json()[
        "receipts"
    ][0]["id"]
    blocked = [
        await client.post(
            f"{API}/batches",
            json={"week_ending_date": sunday.isoformat(), "batch_type": "SPECIAL"},
            headers=deacon,
        ),
        await client.post(
            f"{API}/receipts/{receipt_id}/void", json={"reason": "Kosa"}, headers=treasurer
        ),
        await client.post(
            f"{API}/deposits/{banked_trust.json()['id']}/void",
            json={"reason": "Kosa"},
            headers=treasurer,
        ),
    ]
    for response in blocked:
        assert (response.status_code, response.json()["code"]) == (422, "PERIOD_CLOSED")
        assert (response.json()["year"], response.json()["month"]) == (YEAR, month)

    # Only the administrator reopens, with a recorded reason.
    reason = {"reason": "Mchungaji ameomba: risiti ya wiki ya pili iliandikwa vibaya"}
    assert (await client.post(f"{url}/reopen", json=reason, headers=treasurer)).status_code == 403
    short = await client.post(f"{url}/reopen", json={"reason": "kosa"}, headers=admin)
    assert short.status_code == 400
    reopened = await client.post(f"{url}/reopen", json=reason, headers=admin)
    assert reopened.status_code == 200, reopened.text
    body = reopened.json()
    assert (body["status"], body["reopen_reason"]) == ("OPEN", reason["reason"])
    assert body["closed_by_name"] and body["reopened_by_name"]
    # Open again: it can be closed again (left open, and with no unfinished work, for the
    # next run).
    assert (await client.post(f"{url}/close", headers=treasurer)).status_code == 200
    assert (await client.post(f"{url}/reopen", json=reason, headers=admin)).status_code == 200


async def test_a_month_closes_only_after_it_ends(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    today = church_today()
    response = await client.post(
        f"{API}/periods/{today.year}/{today.month}/close", headers=treasurer
    )
    assert (response.status_code, response.json()["code"]) == (422, "PERIOD_NOT_ENDED")
    bad = await client.post(f"{API}/periods/{today.year}/13/close", headers=treasurer)
    assert bad.json()["code"] == "MONTH_INVALID"
    future = await client.get(f"{API}/periods", params={"year": today.year + 1}, headers=treasurer)
    assert all(p["readiness"] is None for p in future.json())  # not started yet


async def test_who_may_see_periods(client: AsyncClient, make_user: MakeUser) -> None:
    for role, code in [("PASTOR", 200), ("ADMIN", 200), ("AUDITOR", 200), ("CLERK", 403)]:
        headers = await as_user(client, make_user, role)
        assert (await client.get(f"{API}/periods", headers=headers)).status_code == code
