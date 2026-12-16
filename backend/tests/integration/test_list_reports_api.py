"""Printed lists: leadership, membership and assets (step 23, BR-RPT-09..11)."""

from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from app.core.clock import church_today
from app.core.exports import XLSX
from tests.integration.conftest import MakeUser
from tests.integration.test_assets_api import department_id, new_asset
from tests.integration.test_baptisms_api import add, new_event
from tests.integration.test_leadership_api import appoint, new_term, position
from tests.integration.test_members_api import as_user, new_member, unique

pytestmark = pytest.mark.integration

API = "/api/v1"
TODAY = church_today()


def day(offset: int) -> str:
    return (TODAY + timedelta(days=offset)).isoformat()


def cells(report: dict[str, Any], table: int = 0) -> list[list[Any]]:
    return [list(r) for r in report["tables"][table]["rows"]]


def names(report: dict[str, Any]) -> set[str]:
    return {str(c) for t in report["tables"] for r in t["rows"] for c in r if c is not None}


async def test_membership_reports(client: AsyncClient, make_user: MakeUser) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    kwaya = await department_id(client, clerk, "KWAYA")
    leader = await as_user(client, make_user, ("DEPT_LEADER", kwaya))
    url = f"{API}/reports/membership"

    # Someone baptized three days ago, and someone who died yesterday.
    event = await new_event(client, clerk)
    surname = unique("Kimaro")
    added = await add(
        client,
        clerk,
        event["id"],
        new_member={"first_name": "Daudi", "last_name": surname, "gender": "M"},
    )
    assert added.status_code == 201, added.text
    baptized = added.json()["records"][0]
    died = await new_member(client, clerk, gender="M", date_of_birth="1950-02-01")
    changed = await client.post(
        f"{API}/members/{died['id']}/status",
        json={"status": "DECEASED", "effective_date": day(-1), "reason": "Ugonjwa"},
        headers=clerk,
    )
    assert changed.status_code == 200, changed.text
    period = {"date_from": day(-3), "date_to": day(0)}

    baptisms = (await client.get(url, params={"type": "baptisms", **period}, headers=clerk)).json()
    assert baptisms["title"] == "TAARIFA YA UBATIZO"
    row = next(r for r in cells(baptisms) if r[3] == baptized["member_name"])
    assert (row[1], row[4], row[8]) == (day(-3), "Me", baptized["certificate_no"])
    assert [s["role"] for s in baptisms["signers"]] == ["Karani", "Mchungaji"]

    deaths = (await client.get(url, params={"type": "deaths", **period}, headers=clerk)).json()
    row = next(r for r in cells(deaths) if r[2] == died["member_no"])
    assert (row[1], row[4], row[6]) == (day(-1), "Me", "Ugonjwa")

    register = (await client.get(url, params={"type": "register"}, headers=clerk)).json()
    assert baptized["member_name"] in names(register)
    assert died["member_no"] not in names(register)  # active members only by default
    gone = await client.get(url, params={"type": "register", "status": "DECEASED"}, headers=clerk)
    assert died["member_no"] in names(gone.json())

    stats = (await client.get(url, params={"type": "stats", **period}, headers=clerk)).json()
    assert [t["title"] for t in stats["tables"]] == [
        "WASHIRIKI KWA HALI",
        "WASHIRIKI HAI KWA UMRI NA JINSIA",
        "MABADILIKO KATIKA KIPINDI",
    ]
    changes = {r[0]: r[1] for r in cells(stats, 2)}
    assert changes["Wameingia kwa ubatizo"] >= 1
    assert changes["Wamefariki"] >= 1
    by_status = {r[0]: r[1] for r in cells(stats, 0)}
    assert stats["tables"][0]["total"][1] == sum(by_status.values())

    transfers = (await client.get(url, params={"type": "transfers"}, headers=clerk)).json()
    assert [t["title"] for t in transfers["tables"]] == [
        "WALIOHAMIA MAKANISA MENGINE",
        "WALIOHAMIA KWETU",
    ]

    backwards = await client.get(
        url, params={"type": "stats", "date_from": day(0), "date_to": day(-1)}, headers=clerk
    )
    assert (backwards.status_code, backwards.json()["code"]) == (422, "PERIOD_INVALID")
    assert (await client.get(url, params={"type": "stats"}, headers=leader)).status_code == 403
    sheet = await client.get(
        url, params={"type": "baptisms", **period, "format": "xlsx"}, headers=clerk
    )
    assert sheet.status_code == 200
    assert sheet.headers["content-type"] == XLSX
    assert "membership-baptisms-" in sheet.headers["content-disposition"]


async def test_leadership_list(client: AsyncClient, make_user: MakeUser) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    reader = await as_user(client, make_user, "TREASURER", mfa=True)
    term = await new_term(client, clerk)
    leader = await new_member(client, clerk)
    clerk_post = await position(client, clerk, "CLERK")
    made = await appoint(client, clerk, term["id"], clerk_post, leader["id"])
    assert made.status_code == 201, made.text

    url = f"{API}/reports/leadership"
    report = (await client.get(url, params={"term_id": term["id"]}, headers=reader)).json()
    assert report["title"] == f"ORODHA YA VIONGOZI WA KANISA {term['term_year']}"
    officers = report["tables"][0]
    assert officers["title"] == "MAAFISA WA KANISA"
    assert ["Karani", made.json()["member_name"]] == officers["rows"][0][1:3]
    assert "Rasimu" in report["notes"][0]

    missing = await client.get(url, params={"term_id": 99999999}, headers=reader)
    assert missing.status_code == 404


async def test_asset_reports(client: AsyncClient, make_user: MakeUser) -> None:
    manager = await as_user(client, make_user, "TREASURER", mfa=True)
    youth = await department_id(client, manager, "KWAYA")
    leader = await as_user(client, make_user, ("DEPT_LEADER", youth))
    deacon = await as_user(client, make_user, "HEAD_DEACON")
    url = f"{API}/reports/assets"

    soon = await new_asset(
        client,
        manager,
        cost="200000",
        department_id=youth,
        expiry_date=day(5),
        expiry_type="INSURANCE",
    )
    other = await new_asset(client, manager, cost="50000.50")

    register = (await client.get(url, params={"type": "register"}, headers=manager)).json()
    assert register["title"] == "DAFTARI LA MALI ZA KANISA"
    tags = {r[1] for r in cells(register)}
    assert {soon["asset_tag"], other["asset_tag"]} <= tags
    total = register["tables"][0]["total"][-1]
    assert float(total) == pytest.approx(sum(float(r[-1] or 0) for r in cells(register)))
    by_category = {r[0]: r for r in cells(register, 1)}
    assert by_category[soon["category"]["name"]][1] >= 2

    # A department leader's list holds their department's assets only.
    theirs = (await client.get(url, params={"type": "register"}, headers=leader)).json()
    assert soon["asset_tag"] in {r[1] for r in cells(theirs)}
    assert other["asset_tag"] not in {r[1] for r in cells(theirs)}

    expiring = (await client.get(url, params={"type": "expiring"}, headers=manager)).json()
    row = next(r for r in cells(expiring) if r[1] == soon["asset_tag"])
    assert (row[5], row[6], row[7], row[8]) == ("Bima", day(5), 5, "Inaisha")

    disposed = (await client.get(url, params={"type": "disposed"}, headers=manager)).json()
    assert disposed["title"] == "MALI ZILIZOONDOLEWA"

    assert (await client.get(url, params={"type": "register"}, headers=deacon)).status_code == 403
    assert (await client.get(url, params={"type": "nothing"}, headers=manager)).status_code == 400
