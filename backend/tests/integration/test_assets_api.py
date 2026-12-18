"""Assets: register, history, who sees what, and disposals (step 21, BR-AST-01..08)."""

from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from app.core.clock import church_today
from tests.integration.conftest import MakeUser, bearer, login
from tests.integration.test_members_api import as_user, new_member, unique

pytestmark = pytest.mark.integration

API = "/api/v1"
Headers = dict[str, str]
TODAY = church_today()


def day(offset: int) -> str:
    return (TODAY + timedelta(days=offset)).isoformat()


async def category_id(client: AsyncClient, headers: Headers, code: str) -> int:
    found = (await client.get(f"{API}/asset-categories", headers=headers)).json()
    return int(next(c["id"] for c in found if c["code"] == code))


async def department_id(client: AsyncClient, headers: Headers, code: str) -> int:
    found = (await client.get(f"{API}/departments", headers=headers)).json()
    return int(next(d["id"] for d in found if d["code"] == code))


async def new_asset(client: AsyncClient, manager: Headers, **fields: Any) -> dict[str, Any]:
    body = {
        "name": unique("Kinanda "),
        "category_id": await category_id(client, manager, "MUS"),
        "acquisition_method": "PURCHASE",
        **fields,
    }
    made = await client.post(f"{API}/assets", json=body, headers=manager)
    assert made.status_code == 201, made.text
    return dict(made.json())


async def test_register_edit_and_history(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER", mfa=True)
    clerk = await as_user(client, make_user, "CLERK")
    keeper = await new_member(client, clerk)

    refused = await client.post(
        f"{API}/assets",
        json={"name": "Meza", "category_id": 1, "acquisition_method": "PURCHASE"},
        headers=clerk,
    )
    assert refused.status_code == 403
    half = await client.post(
        f"{API}/assets",
        json={
            "name": "Kipaza sauti",
            "category_id": await category_id(client, treasurer, "ELE"),
            "acquisition_method": "DONATION",
            "expiry_date": day(20),
        },
        headers=treasurer,
    )
    assert half.status_code == 400  # an expiry date says what expires (BR-AST-02)

    asset = await new_asset(
        client,
        treasurer,
        department_id=await department_id(client, treasurer, "KWAYA"),
        cost="1250000.00",
        acquisition_date=day(-400),
        supplier_or_donor="Duka la Muziki Arusha",
        custodian_member_id=keeper["id"],
        expiry_date=day(20),
        expiry_type="WARRANTY",
    )
    assert asset["asset_tag"].startswith("MKG-MUS-")
    assert (asset["status"], asset["condition"], asset["expires_in_days"]) == ("ACTIVE", "GOOD", 20)
    assert asset["custodian"]["id"] == keeper["id"]
    assert asset["allowed"] == ["edit", "dispose"]
    assert [e["event_type"] for e in asset["events"]] == ["CREATED"]
    aid = asset["id"]

    future = await client.patch(
        f"{API}/assets/{aid}", json={"acquisition_date": day(1)}, headers=treasurer
    )
    assert future.json()["code"] == "ACQUISITION_DATE_IN_FUTURE"
    gone = await client.patch(f"{API}/assets/{aid}", json={"expiry_type": None}, headers=treasurer)
    assert gone.json()["code"] == "EXPIRY_TYPE_REQUIRED"

    # BR-AST-04: condition, location, status and expiry changes are kept in history.
    changed = await client.patch(
        f"{API}/assets/{aid}",
        json={
            "condition": "FAIR",
            "location": "Stoo ya kwaya",
            "status": "UNDER_REPAIR",
            "expiry_date": day(400),
            "expiry_type": "WARRANTY",
            "note": "Kibodi moja imeharibika",
        },
        headers=treasurer,
    )
    assert changed.status_code == 200, changed.text
    events = {e["event_type"]: e for e in changed.json()["events"]}
    assert (events["CONDITION"]["old_value"], events["CONDITION"]["new_value"]) == ("GOOD", "FAIR")
    assert events["LOCATION"]["new_value"] == "Stoo ya kwaya"
    assert events["STATUS"]["new_value"] == "UNDER_REPAIR"
    assert events["EXPIRY_RENEWED"]["new_value"] == f"{day(400)} WARRANTY"
    assert events["CONDITION"]["note"] == "Kibodi moja imeharibika"
    noted = await client.patch(
        f"{API}/assets/{aid}", json={"note": "Imepelekwa kwa fundi"}, headers=treasurer
    )
    assert noted.json()["events"][0]["event_type"] == "NOTE"
    handed = await client.patch(
        f"{API}/assets/{aid}", json={"custodian_member_id": None}, headers=treasurer
    )
    custodian = handed.json()["events"][0]
    assert (custodian["event_type"], custodian["new_value"]) == ("CUSTODIAN", None)
    assert custodian["old_value"].startswith(keeper["first_name"])

    # BR-AST-03 / BRL-11: only assets with an expiry come up, expired ones included.
    expired = await new_asset(client, treasurer, expiry_date=day(-2), expiry_type="INSURANCE")
    without = await new_asset(client, treasurer)
    soon = await client.get(f"{API}/assets?expiring_within_days=30", headers=treasurer)
    ids = [i["id"] for i in soon.json()["items"]]
    assert expired["id"] in ids
    assert aid not in ids and without["id"] not in ids
    alerts = await client.get(f"{API}/assets?expiring=true", headers=treasurer)
    assert expired["id"] in [i["id"] for i in alerts.json()["items"]]
    register = (await client.get(f"{API}/assets?q={asset['asset_tag']}", headers=clerk)).json()
    assert ([i["id"] for i in register["items"]], register["total_cost"]) == ([aid], "1250000.00")
    assert register["expiry_alert_days"] >= 1

    taken = await client.post(
        f"{API}/asset-categories", json={"code": "MUS", "name": "Muziki"}, headers=treasurer
    )
    assert (taken.status_code, taken.json()["code"]) == (409, "ASSET_CATEGORY_CODE_TAKEN")
    lower = await client.post(
        f"{API}/asset-categories", json={"code": "mus", "name": "Muziki"}, headers=treasurer
    )
    assert lower.status_code == 400


async def test_who_sees_and_changes_what(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER", mfa=True)
    clerk = await as_user(client, make_user, "CLERK")
    kwaya = await department_id(client, treasurer, "KWAYA")
    keeper = await new_member(client, clerk)
    choir_asset = await new_asset(client, treasurer, department_id=kwaya)
    kept = await new_asset(client, treasurer, custodian_member_id=keeper["id"])
    other = await new_asset(client, treasurer)

    # A department leader sees their department's assets only.
    leader = await as_user(client, make_user, ("DEPT_LEADER", kwaya))
    seen = (await client.get(f"{API}/assets", headers=leader)).json()["items"]
    assert choir_asset["id"] in [i["id"] for i in seen]
    assert {i["department"]["id"] for i in seen if i["department"]} <= {kwaya}
    hidden = await client.get(f"{API}/assets/{other['id']}", headers=leader)
    assert (hidden.status_code, hidden.json()["code"]) == (404, "ASSET_NOT_FOUND")

    # A custodian sees and updates only what they keep, and only condition and location.
    custodian = bearer(
        await login(client, await make_user("ASSET_CUSTODIAN", member_id=keeper["id"]))
    )
    mine = (await client.get(f"{API}/assets", headers=custodian)).json()["items"]
    assert [i["id"] for i in mine] == [kept["id"]]
    detail = (await client.get(f"{API}/assets/{kept['id']}", headers=custodian)).json()
    assert detail["allowed"] == ["edit_custody"]
    fixed = await client.patch(
        f"{API}/assets/{kept['id']}",
        json={"condition": "POOR", "location": "Nyumbani kwa mtunzaji", "note": "Imevunjika"},
        headers=custodian,
    )
    assert fixed.status_code == 200, fixed.text
    assert fixed.json()["condition"] == "POOR"
    priced = await client.patch(
        f"{API}/assets/{kept['id']}", json={"cost": "10.00"}, headers=custodian
    )
    assert priced.status_code == 403
    elsewhere = await client.patch(
        f"{API}/assets/{other['id']}", json={"condition": "POOR"}, headers=custodian
    )
    assert elsewhere.status_code == 404

    # Someone without assets.read is refused.
    deacon = await as_user(client, make_user, "HEAD_DEACON")
    assert (await client.get(f"{API}/assets", headers=deacon)).status_code == 403


async def test_disposal_from_request_to_completion(
    client: AsyncClient, make_user: MakeUser
) -> None:
    treasurer = await as_user(client, make_user, "TREASURER", mfa=True)
    pastor = await as_user(client, make_user, "PASTOR", mfa=True)
    asset = await new_asset(client, treasurer, cost="300000.00")
    aid = asset["id"]

    body = {"method": "SALE", "reason": "Kimechakaa, kinauzwa", "expected_proceeds": "50000"}
    assert (
        await client.post(f"{API}/assets/{aid}/disposals", json=body, headers=pastor)
    ).status_code == 403
    asked = await client.post(f"{API}/assets/{aid}/disposals", json=body, headers=treasurer)
    assert asked.status_code == 201, asked.text
    d = asked.json()
    assert (d["status"], d["allowed"]) == ("REQUESTED", ["cancel"])
    again = await client.post(f"{API}/assets/{aid}/disposals", json=body, headers=treasurer)
    assert again.json()["code"] == "ASSET_DISPOSAL_OPEN"
    pending = (await client.get(f"{API}/assets/{aid}", headers=treasurer)).json()
    assert (pending["status"], pending["allowed"]) == ("PENDING_DISPOSAL", ["edit"])
    stuck = await client.patch(f"{API}/assets/{aid}", json={"status": "LOST"}, headers=treasurer)
    assert stuck.json()["code"] == "ASSET_PENDING_DISPOSAL"

    did = d["id"]
    seen = (await client.get(f"{API}/asset-disposals?status=REQUESTED", headers=pastor)).json()
    assert did in [x["id"] for x in seen]
    assert next(x for x in seen if x["id"] == did)["allowed"] == ["approve", "reject"]
    early = await client.post(
        f"{API}/asset-disposals/{did}/complete",
        json={"disposal_date": day(0), "actual_proceeds": "45000"},
        headers=treasurer,
    )
    assert (early.status_code, early.json()["code"]) == (409, "DISPOSAL_WRONG_STATUS")
    no_minute = await client.post(f"{API}/asset-disposals/{did}/approve", json={}, headers=pastor)
    assert no_minute.json()["code"] == "DISPOSAL_MINUTE_REQUIRED"
    approved = await client.post(
        f"{API}/asset-disposals/{did}/approve",
        json={"board_minute_ref": "Bodi 9/2026"},
        headers=pastor,
    )
    assert approved.json()["status"] == "APPROVED", approved.text

    unpaid = await client.post(
        f"{API}/asset-disposals/{did}/complete", json={"disposal_date": day(0)}, headers=treasurer
    )
    assert unpaid.json()["code"] == "DISPOSAL_PROCEEDS_REQUIRED"
    before = await client.post(
        f"{API}/asset-disposals/{did}/complete",
        json={"disposal_date": day(-1), "actual_proceeds": "45000"},
        headers=treasurer,
    )
    assert before.json()["code"] == "DISPOSAL_DATE_TOO_EARLY"
    done = await client.post(
        f"{API}/asset-disposals/{did}/complete",
        json={"disposal_date": day(0), "actual_proceeds": "45000", "buyer_recipient": "Juma"},
        headers=treasurer,
    )
    assert done.status_code == 200, done.text
    assert (done.json()["status"], done.json()["actual_proceeds"]) == ("COMPLETED", "45000.00")

    # BRL-10: a disposed asset is not changed or disposed of again.
    final = (await client.get(f"{API}/assets/{aid}", headers=treasurer)).json()
    assert (final["status"], final["allowed"]) == ("DISPOSED", [])
    frozen = await client.patch(f"{API}/assets/{aid}", json={"location": "X"}, headers=treasurer)
    assert (frozen.status_code, frozen.json()["code"]) == (409, "ASSET_DISPOSED")
    twice = await client.post(f"{API}/assets/{aid}/disposals", json=body, headers=treasurer)
    assert twice.json()["code"] == "ASSET_DISPOSED"
    period = await client.get(
        f"{API}/asset-disposals?date_from={day(0)}&date_to={day(0)}", headers=pastor
    )
    assert did in [x["id"] for x in period.json()]


async def test_rejected_and_withdrawn_disposals_restore_the_status(
    client: AsyncClient, make_user: MakeUser
) -> None:
    treasurer = await as_user(client, make_user, "TREASURER", mfa=True)
    pastor = await as_user(client, make_user, "PASTOR", mfa=True)
    head_elder = await as_user(client, make_user, "HEAD_ELDER", mfa=True)
    asset = await new_asset(client, treasurer)
    aid = asset["id"]
    lost = await client.patch(f"{API}/assets/{aid}", json={"status": "LOST"}, headers=treasurer)
    assert lost.json()["status"] == "LOST"

    body = {"method": "THEFT_LOSS", "reason": "Kiliibwa mwezi uliopita"}
    first = (
        await client.post(f"{API}/assets/{aid}/disposals", json=body, headers=treasurer)
    ).json()
    # Board answer Q6: only the Pastor decides disposals.
    refused = await client.post(
        f"{API}/asset-disposals/{first['id']}/reject", json={"comment": "x"}, headers=head_elder
    )
    assert refused.status_code == 403, refused.text
    blank = await client.post(
        f"{API}/asset-disposals/{first['id']}/reject", json={}, headers=pastor
    )
    assert blank.json()["code"] == "DISPOSAL_COMMENT_REQUIRED"
    rejected = await client.post(
        f"{API}/asset-disposals/{first['id']}/reject",
        json={"comment": "Tafuteni tena kwanza"},
        headers=pastor,
    )
    assert rejected.json()["status"] == "REJECTED", rejected.text
    back = (await client.get(f"{API}/assets/{aid}", headers=treasurer)).json()
    assert back["status"] == "LOST"

    second = (
        await client.post(f"{API}/assets/{aid}/disposals", json=body, headers=treasurer)
    ).json()
    withdrawn = await client.post(
        f"{API}/asset-disposals/{second['id']}/cancel",
        json={"reason": "Kimepatikana"},
        headers=treasurer,
    )
    assert (withdrawn.json()["status"], withdrawn.json()["cancel_reason"]) == (
        "CANCELLED",
        "Kimepatikana",
    )
    again = (await client.get(f"{API}/assets/{aid}", headers=treasurer)).json()
    assert again["status"] == "LOST"
    assert [d["status"] for d in again["disposals"]] == ["CANCELLED", "REJECTED"]
    statuses = [e["new_value"] for e in again["events"] if e["event_type"] == "STATUS"]
    assert statuses[:4] == ["LOST", "PENDING_DISPOSAL", "LOST", "PENDING_DISPOSAL"]
