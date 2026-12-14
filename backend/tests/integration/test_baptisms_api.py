"""Baptism events, the people baptized and their certificates (step 20, BR-BAP-01..05)."""

from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from app.core.clock import church_today
from tests.integration.conftest import MakeUser
from tests.integration.test_members_api import as_user, new_member, unique

pytestmark = pytest.mark.integration

API = "/api/v1"
Headers = dict[str, str]
TODAY = church_today()


def day(offset: int) -> str:
    return (TODAY + timedelta(days=offset)).isoformat()


async def new_event(client: AsyncClient, clerk: Headers, **fields: Any) -> dict[str, Any]:
    body = {
        "event_date": day(-3),
        "location": unique("Mto "),
        "officiating_pastor": "Mch. Laizer",
        **fields,
    }
    made = await client.post(f"{API}/baptism-events", json=body, headers=clerk)
    assert made.status_code == 201, made.text
    return dict(made.json())


async def add(client: AsyncClient, clerk: Headers, event_id: int, **body: Any) -> Any:
    return await client.post(
        f"{API}/baptism-events/{event_id}/candidates", json=body, headers=clerk
    )


async def test_a_baptism_makes_new_and_known_people_members(
    client: AsyncClient, make_user: MakeUser
) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    pastor = await as_user(client, make_user, "PASTOR", mfa=True)
    treasurer = await as_user(client, make_user, "TREASURER", mfa=True)

    future = await client.post(
        f"{API}/baptism-events",
        json={"event_date": day(1), "location": "Mto Themi", "officiating_pastor": "Mch. A"},
        headers=clerk,
    )
    assert (future.status_code, future.json()["code"]) == (422, "BAPTISM_DATE_IN_FUTURE")
    refused = await client.post(
        f"{API}/baptism-events",
        json={"event_date": day(-3), "location": "Mto Themi", "officiating_pastor": "Mch. A"},
        headers=treasurer,
    )
    assert refused.status_code == 403

    event = await new_event(client, clerk)
    assert (event["baptized"], event["records"], event["allowed"]) == (
        0,
        [],
        ["edit", "add_candidate"],
    )
    eid = event["id"]

    # BR-BAP-02: a new person becomes a member joined by baptism.
    surname = unique("Kimaro")
    added = await add(
        client,
        clerk,
        eid,
        new_member={"first_name": "Daudi", "last_name": surname, "gender": "M"},
    )
    assert added.status_code == 201, added.text
    first = added.json()["records"][0]
    year = TODAY - timedelta(days=3)
    assert first["certificate_no"].startswith(f"UB-{year.year}-")
    assert first["member_status"] == "ACTIVE"
    member = (await client.get(f"{API}/members/{first['member_id']}", headers=pastor)).json()
    assert (
        member["join_method"],
        member["join_date"],
        member["baptism_date"],
        member["baptism_place"],
        member["baptized_by"],
    ) == ("BAPTISM", day(-3), day(-3), event["location"], "Mch. Laizer")

    # BR-BAP-03: a child already on record is linked, not entered twice.
    child = await new_member(
        client, clerk, membership_status="NON_MEMBER", date_of_birth="2012-05-01"
    )
    linked = await add(client, clerk, eid, member_id=child["id"])
    assert linked.status_code == 201, linked.text
    assert linked.json()["baptized"] == 2
    seen = (await client.get(f"{API}/members/{child['id']}", headers=pastor)).json()
    assert (seen["membership_status"], seen["join_method"]) == ("ACTIVE", "BAPTISM")
    baptized = [h for h in seen["status_history"] if h["reason"] == "Baptized"]
    assert [(h["from_status"], h["to_status"], h["effective_date"]) for h in baptized] == [
        ("NON_MEMBER", "ACTIVE", day(-3))
    ]
    numbers = [r["certificate_no"] for r in linked.json()["records"]]
    assert len(set(numbers)) == 2

    twice = await add(client, clerk, eid, member_id=child["id"])
    assert (twice.status_code, twice.json()["code"]) == (409, "BAPTISM_ALREADY_RECORDED")
    active = await new_member(client, clerk)
    already = await add(client, clerk, eid, member_id=active["id"])
    assert (already.status_code, already.json()["code"]) == (422, "MEMBER_ALREADY_ACTIVE")
    unborn = await new_member(client, clerk, membership_status="NON_MEMBER", date_of_birth=day(-1))
    early = await add(client, clerk, eid, member_id=unborn["id"])
    assert early.json()["code"] == "BAPTISM_DATE_BEFORE_BIRTH"

    # Once people are recorded only the notes change.
    moved = await client.patch(
        f"{API}/baptism-events/{eid}", json={"location": "Kanisani"}, headers=clerk
    )
    assert (moved.status_code, moved.json()["code"]) == (409, "BAPTISM_EVENT_HAS_CANDIDATES")
    noted = await client.patch(
        f"{API}/baptism-events/{eid}", json={"notes": "Wavulana 1, wasichana 1"}, headers=clerk
    )
    assert noted.json()["notes"] == "Wavulana 1, wasichana 1", noted.text

    # The pastor reads, without actions; the member's record shows the baptism.
    read = (await client.get(f"{API}/baptism-events/{eid}", headers=pastor)).json()
    assert (read["baptized"], read["allowed"]) == (2, [])
    mine = await client.get(f"{API}/baptism-records?member_id={child['id']}", headers=pastor)
    assert [r["baptism_event_id"] for r in mine.json()] == [eid]
    deacon = await as_user(client, make_user, "HEAD_DEACON")
    assert (await client.get(f"{API}/baptism-events", headers=deacon)).status_code == 403

    # BR-BAP-05: a period's baptisms.
    period = await client.get(
        f"{API}/baptism-events?date_from={day(-3)}&date_to={day(-3)}", headers=pastor
    )
    assert eid in [e["id"] for e in period.json()]
    before = await client.get(f"{API}/baptism-events?date_to={day(-4)}", headers=pastor)
    assert eid not in [e["id"] for e in before.json()]

    # BR-BAP-04: the certificate (only the clerk prints it).
    rid = read["records"][0]["id"]
    assert (
        await client.get(f"{API}/baptism-records/{rid}/certificate.pdf", headers=pastor)
    ).status_code == 403
    cert = await client.get(f"{API}/baptism-records/{rid}/certificate.pdf", headers=clerk)
    if cert.status_code == 503:
        assert cert.json()["code"] == "PDF_UNAVAILABLE"  # no Pango on this machine
    else:
        assert (cert.status_code, cert.headers["content-type"]) == (200, "application/pdf")
        assert cert.content.startswith(b"%PDF")


async def test_an_empty_baptism_can_be_corrected(client: AsyncClient, make_user: MakeUser) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    event = await new_event(client, clerk)
    fixed = await client.patch(
        f"{API}/baptism-events/{event['id']}",
        json={"event_date": day(-4), "location": "Mto Themi", "officiating_pastor": "Mch. B"},
        headers=clerk,
    )
    assert fixed.status_code == 200, fixed.text
    assert (fixed.json()["event_date"], fixed.json()["officiating_pastor"]) == (day(-4), "Mch. B")
    ahead = await client.patch(
        f"{API}/baptism-events/{event['id']}", json={"event_date": day(2)}, headers=clerk
    )
    assert ahead.json()["code"] == "BAPTISM_DATE_IN_FUTURE"
    removed = await new_member(client, clerk)
    gone = await client.post(
        f"{API}/members/{removed['id']}/status",
        json={"status": "DECEASED", "effective_date": day(-1), "reason": "Amefariki"},
        headers=clerk,
    )
    assert gone.status_code == 200, gone.text
    refused = await add(client, clerk, event["id"], member_id=removed["id"])
    assert refused.json()["code"] == "MEMBER_CANNOT_BE_BAPTIZED"
    missing = await client.get(f"{API}/baptism-events/999999999", headers=clerk)
    assert (missing.status_code, missing.json()["code"]) == (404, "BAPTISM_EVENT_NOT_FOUND")
