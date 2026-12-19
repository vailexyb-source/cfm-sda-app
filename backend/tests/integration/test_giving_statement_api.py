"""Member giving statements (step 27, BR-RPT-06).

Batches are SPECIAL batches dated yesterday (see test_receipts_api); the members and the
household are new for each run, so the statements hold only what the test entered.
"""

import io
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from openpyxl import load_workbook

from app.core.exports import XLSX
from tests.integration.conftest import MakeUser, bearer, login
from tests.integration.test_members_api import as_user as as_scoped_user
from tests.integration.test_members_api import new_member, unique
from tests.integration.test_receipts_api import Headers, as_user, new_batch, row, save

pytestmark = pytest.mark.integration

API = "/api/v1"
URL = f"{API}/reports/giving-statement"
YESTERDAY = date.today() - timedelta(days=1)


def summary(report: dict[str, Any]) -> list[tuple[str, int, Decimal]]:
    return [(r[1], r[3], Decimal(r[4])) for r in report["tables"][0]["rows"]]


def total(report: dict[str, Any]) -> tuple[int, Decimal]:
    last = report["tables"][0]["total"]
    return last[3], Decimal(last[4])


async def category_ids(client: AsyncClient, headers: Headers) -> dict[str, int]:
    categories = (await client.get(f"{API}/income-categories", headers=headers)).json()
    return {c["code"]: c["id"] for c in categories}


async def post(client: AsyncClient, batch_id: int, deacon: Headers, treasurer: Headers) -> None:
    counted = await client.put(
        f"{API}/batches/{batch_id}/cash-count",
        json={"count_details": {"1000": 43}},
        headers=deacon,
    )
    assert counted.status_code == 200, counted.text
    for step, who in (("submit", deacon), ("verify", treasurer), ("post", treasurer)):
        body = {"note": "Sawa"} if step == "verify" else None
        done = await client.post(f"{API}/batches/{batch_id}/{step}", json=body, headers=who)
        assert done.status_code == 200, done.text


async def test_statements_for_a_member_and_a_household(
    client: AsyncClient, make_user: MakeUser
) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    treasurer = await as_user(client, make_user, "TREASURER")
    deacon = await as_user(client, make_user, "HEAD_DEACON")
    codes = await category_ids(client, treasurer)
    zaka, sadaka = codes["ZAKA"], codes["SADAKA_PAMOJA"]

    family = await client.post(
        f"{API}/households", json={"name": f"Familia ya {unique()}"}, headers=clerk
    )
    assert family.status_code == 201, family.text
    household = family.json()
    head = await new_member(client, clerk, household_id=household["id"], household_role="HEAD")
    spouse = await new_member(client, clerk, household_id=household["id"], household_role="SPOUSE")
    other = await new_member(client, clerk)

    batch = await new_batch(client, deacon, description="Michango ya majaribio")
    saved = await save(
        client,
        deacon,
        batch["id"],
        [
            {
                "giver_type": "MEMBER",
                "member_id": head["id"],
                "lines": {str(zaka): "20000", str(sadaka): "5000"},
            },
            row(zaka, "1000", giver_type="MEMBER", member_id=head["id"]),  # voided below
            row(zaka, "3000", giver_type="MEMBER", member_id=spouse["id"]),
            row(sadaka, "4000", giver_type="HOUSEHOLD", household_id=household["id"]),
            row(zaka, "9999", giver_type="MEMBER", member_id=other["id"]),
        ],
    )
    assert saved.status_code == 200, saved.text
    receipts = saved.json()["receipts"]
    await post(client, batch["id"], deacon, treasurer)
    voided = await client.post(
        f"{API}/receipts/{receipts[1]['id']}/void",
        json={"reason": "Mara mbili"},
        headers=treasurer,
    )
    assert voided.status_code == 200, voided.text
    # A batch not yet posted is not in the books, so not on the statement.
    draft = await new_batch(client, deacon)
    unposted = await save(
        client, deacon, draft["id"], [row(zaka, "777", giver_type="MEMBER", member_id=head["id"])]
    )
    assert unposted.status_code == 200, unposted.text

    period = {"date_from": YESTERDAY.isoformat(), "date_to": YESTERDAY.isoformat()}
    mine = await client.get(URL, params={"member_id": head["id"], **period}, headers=treasurer)
    assert mine.status_code == 200, mine.text
    statement = mine.json()
    assert statement["title"] == "TAARIFA YA MICHANGO YA MSHIRIKI"
    assert statement["confidential"] is True
    assert head["member_no"] in statement["notes"][0]
    assert summary(statement) == [
        ("Zaka", 1, Decimal("20000.00")),
        ("Sadaka ya Pamoja", 1, Decimal("5000.00")),
    ]
    assert total(statement) == (1, Decimal("25000.00"))
    detail = statement["tables"][1]
    assert detail["columns"][2]["label"] == "Njia"  # no giver column for one member
    assert [r[1] for r in detail["rows"]] == [receipts[0]["receipt_no"]] * 2
    assert [s["role"] for s in statement["signers"]] == ["Mhazini"]

    theirs = await client.get(
        URL, params={"household_id": household["id"], **period}, headers=treasurer
    )
    family_statement = theirs.json()
    assert family_statement["title"] == "TAARIFA YA MICHANGO YA FAMILIA"
    assert summary(family_statement) == [
        ("Zaka", 2, Decimal("23000.00")),
        ("Sadaka ya Pamoja", 2, Decimal("9000.00")),
    ]
    assert total(family_statement) == (3, Decimal("32000.00"))
    givers = {r[2] for r in family_statement["tables"][1]["rows"]}
    assert givers == {receipts[0]["giver_name"], receipts[2]["giver_name"], household["name"]}

    # Another period: nothing given.
    earlier = {"date_from": "2001-01-01", "date_to": "2001-12-31"}
    empty = await client.get(URL, params={"member_id": head["id"], **earlier}, headers=treasurer)
    assert empty.json()["tables"][0]["rows"] == []
    assert total(empty.json()) == (0, Decimal("0"))

    # The member, signed in with an account linked to them, sees the same statement of
    # their own, and only their own (BRS §8.3 Q3).
    own_url = f"{API}/reports/my-giving"
    member = bearer(await login(client, await make_user("MEMBER", member_id=head["id"])))
    own = await client.get(own_url, params={**period, "member_id": other["id"]}, headers=member)
    assert own.status_code == 200, own.text
    assert summary(own.json()) == summary(statement)
    assert any("kwa jina la familia haimo" in n for n in own.json()["notes"])
    refused = await client.get(URL, params={"member_id": head["id"]}, headers=member)
    assert refused.status_code == 403
    unlinked = bearer(await login(client, await make_user("MEMBER")))
    nobody = await client.get(own_url, headers=unlinked)
    assert (nobody.status_code, nobody.json()["code"]) == (404, "NO_MEMBER_LINKED")
    assert (await client.get(own_url, headers=treasurer)).status_code == 403  # no giving.own
    admin = await as_user(client, make_user, "ADMIN")
    linked = await client.get(f"{API}/users", params={"member_id": head["id"]}, headers=admin)
    assert [u["member_id"] for u in linked.json()["items"]] == [head["id"]]

    excel = await client.get(
        URL, params={"member_id": head["id"], "format": "xlsx", **period}, headers=treasurer
    )
    assert excel.status_code == 200, excel.text
    assert excel.headers["content-type"].startswith(XLSX)
    sheet = load_workbook(io.BytesIO(excel.content)).active
    assert sheet is not None
    assert sheet["A3"].value == "SIRI · CONFIDENTIAL"


async def test_who_may_read_giving_and_the_audit_trail(
    client: AsyncClient, make_user: MakeUser
) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    member = await new_member(client, clerk)
    params = {"member_id": member["id"]}
    leader = await as_scoped_user(client, make_user, ("DEPT_LEADER", 6), mfa=True)
    auditor = await as_user(client, make_user, "AUDITOR")
    # Clerks and department leaders see totals only, never one person's giving.
    assert (await client.get(URL, params=params, headers=clerk)).status_code == 403
    assert (await client.get(URL, params=params, headers=leader)).status_code == 403
    assert (await client.get(URL, params=params, headers=auditor)).status_code == 200

    neither = await client.get(URL, headers=auditor)
    assert (neither.status_code, neither.json()["code"]) == (422, "GIVER_REQUIRED")
    both = await client.get(URL, params={**params, "household_id": 1}, headers=auditor)
    assert both.json()["code"] == "GIVER_REQUIRED"
    missing = await client.get(URL, params={"member_id": 999_999_999}, headers=auditor)
    assert (missing.status_code, missing.json()["code"]) == (404, "MEMBER_NOT_FOUND")
    backwards = await client.get(
        URL,
        params={**params, "date_from": "2026-02-01", "date_to": "2026-01-01"},
        headers=auditor,
    )
    assert backwards.json()["code"] == "PERIOD_INVALID"

    pastor_user = await make_user("PASTOR", mfa=True)
    pastor = bearer(await login(client, pastor_user))
    period = {"date_from": "2026-01-01", "date_to": "2026-06-30"}
    assert (await client.get(URL, params={**params, **period}, headers=pastor)).status_code == 200
    log = await client.get(
        f"{API}/audit-logs",
        params={"user_id": pastor_user.id, "entity_type": "report"},
        headers=pastor,
    )
    entry = log.json()["items"][0]
    assert entry["action"] == "VIEW"
    assert entry["after_data"] == {
        "report": "giving-statement",
        "member_id": member["id"],
        "household_id": None,
        **period,
    }
