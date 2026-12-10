"""Leadership: positions, terms and appointments (step 18, BR-DEP-02..08).

Terms stay in the shared test database: a year has one term and only one term is
current, so each test takes a free year from 2030 to 2100 (the year is a label; the
dates are around today so that leaders can step down "today"), and a test that needs a
current term first closes whichever term is current.
"""

import random
from datetime import date, timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from app.core.clock import church_today
from tests.integration.conftest import MakeUser
from tests.integration.test_fund_requests_api import department
from tests.integration.test_members_api import as_user, new_member, unique

pytestmark = pytest.mark.integration

API = "/api/v1"
Headers = dict[str, str]


async def new_term(
    client: AsyncClient, clerk: Headers, start: date | None = None, days: int = 365
) -> dict[str, Any]:
    start = start or church_today() - timedelta(days=30)
    for _ in range(40):
        year = random.randint(2030, 2100)  # noqa: S311 - test data
        body = {
            "term_year": year,
            "start_date": start.isoformat(),
            "end_date": (start + timedelta(days=days)).isoformat(),
            "election_date": (start - timedelta(days=40)).isoformat(),
        }
        made = await client.post(f"{API}/leadership-terms", json=body, headers=clerk)
        if made.status_code == 201:
            return dict(made.json())
        assert made.json()["code"] == "TERM_YEAR_TAKEN", made.text
    pytest.skip("no free term year left in the test database")


async def close_current(client: AsyncClient, clerk: Headers) -> None:
    current = await client.get(f"{API}/leadership-terms/current", headers=clerk)
    if current.status_code == 200:
        closed = await client.post(
            f"{API}/leadership-terms/{current.json()['id']}/close", headers=clerk
        )
        assert closed.status_code == 200, closed.text


async def position(
    client: AsyncClient, headers: Headers, code: str, department_id: int | None = None
) -> int:
    params: dict[str, Any] = (
        {"department_id": department_id} if department_id else {"church_offices": True}
    )
    positions = (await client.get(f"{API}/positions", params=params, headers=headers)).json()
    return int(next(p["id"] for p in positions if p["code"] == code))


async def appoint(
    client: AsyncClient, clerk: Headers, term_id: int, position_id: int, member_id: int, **more: Any
) -> Any:
    return await client.post(
        f"{API}/leadership-terms/{term_id}/appointments",
        json={"position_id": position_id, "member_id": member_id, **more},
        headers=clerk,
    )


async def test_positions(client: AsyncClient, make_user: MakeUser) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    treasurer = await as_user(client, make_user, "TREASURER", mfa=True)
    offices = (
        await client.get(f"{API}/positions", params={"church_offices": True}, headers=treasurer)
    ).json()
    assert {"HEAD_ELDER", "ELDER", "TREASURER", "CLERK", "DEACONESS"} <= {
        p["code"] for p in offices
    }
    assert all(p["department_id"] is None for p in offices)
    kwaya = await department(client, clerk, "KWAYA")
    choir = (
        await client.get(f"{API}/positions", params={"department_id": kwaya}, headers=clerk)
    ).json()
    assert [(p["code"], p["is_head"], p["max_holders"]) for p in choir[:3]] == [
        ("LEADER", True, 1),
        ("ASSISTANT", False, None),
        ("SECRETARY", False, 1),
    ]

    code = unique("P").upper()
    body = {
        "department_id": kwaya,
        "code": code,
        "title_sw": "Mpiga kinanda",
        "title_en": "Pianist",
    }
    made = await client.post(f"{API}/positions", json=body, headers=clerk)
    assert made.status_code == 201, made.text
    assert made.json()["department_code"] == "KWAYA"
    again = await client.post(f"{API}/positions", json=body, headers=clerk)
    assert (again.status_code, again.json()["code"]) == (409, "POSITION_CODE_TAKEN")
    head = {**body, "code": unique("H").upper(), "is_head": True}
    second_head = await client.post(f"{API}/positions", json=head, headers=clerk)
    assert (second_head.status_code, second_head.json()["code"]) == (409, "DEPARTMENT_HAS_HEAD")
    church_head = {**head, "department_id": None}
    assert (
        await client.post(f"{API}/positions", json=church_head, headers=clerk)
    ).status_code == 400
    assert (await client.post(f"{API}/positions", json=body, headers=treasurer)).status_code == 403

    changed = await client.patch(
        f"{API}/positions/{made.json()['id']}",
        json={"max_holders": 2, "is_active": False},
        headers=clerk,
    )
    assert (changed.json()["max_holders"], changed.json()["is_active"]) == (2, False)

    # A new department gets its leader, assistant and secretary.
    admin = await as_user(client, make_user, "ADMIN", mfa=True)
    dept = await client.post(
        f"{API}/departments",
        json={"code": "T_" + unique("D").upper(), "name_sw": "Idara mpya", "name_en": "New"},
        headers=admin,
    )
    assert dept.status_code == 201, dept.text
    new_positions = (
        await client.get(
            f"{API}/positions", params={"department_id": dept.json()["id"]}, headers=clerk
        )
    ).json()
    assert [p["code"] for p in new_positions] == ["LEADER", "ASSISTANT", "SECRETARY"]


async def test_prepare_and_activate_a_term(client: AsyncClient, make_user: MakeUser) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    deacon = await as_user(client, make_user, "HEAD_DEACON", mfa=True)
    treasurer = await as_user(client, make_user, "TREASURER", mfa=True)
    kwaya = await department(client, clerk, "KWAYA")
    leader = await position(client, clerk, "LEADER", kwaya)
    head_elder = await position(client, clerk, "HEAD_ELDER")
    elder = await position(client, clerk, "ELDER")
    a = await new_member(client, clerk, phone="0712000111")
    b = await new_member(client, clerk)
    child = await new_member(client, clerk, membership_status="NON_MEMBER")

    term = await new_term(client, clerk)
    tid = term["id"]
    assert (term["status"], term["allowed"]) == ("DRAFT", ["edit", "appoint", "activate", "copy"])
    assert (
        await client.post(f"{API}/leadership-terms", json={}, headers=treasurer)
    ).status_code == 403

    made = await appoint(client, clerk, tid, leader, a["id"])
    assert made.status_code == 201, made.text
    assert (made.json()["start_date"], made.json()["department_code"]) == (
        term["start_date"],
        "KWAYA",
    )
    full = await appoint(client, clerk, tid, leader, b["id"])
    assert (full.status_code, full.json()["code"]) == (422, "POSITION_FULL")
    twice = await appoint(client, clerk, tid, elder, b["id"])
    assert twice.status_code == 201
    again = await appoint(client, clerk, tid, elder, b["id"])
    assert (again.status_code, again.json()["code"]) == (409, "ALREADY_APPOINTED")
    not_member = await appoint(client, clerk, tid, head_elder, child["id"])
    assert (not_member.status_code, not_member.json()["code"]) == (422, "MEMBER_NOT_ACTIVE")
    outside = await appoint(client, clerk, tid, head_elder, b["id"], start_date="2001-01-01")
    assert outside.json()["code"] == "APPOINTMENT_DATE_OUTSIDE_TERM"

    # A draft's mistakes are removed; in the current term they are ended instead.
    assert (
        await client.delete(f"{API}/appointments/{twice.json()['id']}", headers=clerk)
    ).status_code == 204
    assert (await appoint(client, clerk, tid, head_elder, b["id"])).status_code == 201

    await close_current(client, clerk)
    active = await client.post(f"{API}/leadership-terms/{tid}/activate", headers=clerk)
    assert active.status_code == 200, active.text
    assert active.json()["status"] == "CURRENT"
    assert active.json()["active_appointments"] == 2
    current = (await client.get(f"{API}/leadership-terms/current", headers=deacon)).json()
    assert current["id"] == tid
    assert current["allowed"] == []

    # BR-DEP-04: the department's current leader; phone numbers for member readers only.
    seen = (await client.get(f"{API}/departments/{kwaya}/leaders", headers=clerk)).json()
    assert [(x["member_id"], x["is_head"], x["phone"]) for x in seen] == [
        (a["id"], True, "+255712000111")
    ]
    hidden = (await client.get(f"{API}/departments/{kwaya}/leaders", headers=deacon)).json()
    assert hidden[0]["phone"] is None
    stuck = await client.delete(f"{API}/appointments/{made.json()['id']}", headers=clerk)
    assert (stuck.status_code, stuck.json()["code"]) == (409, "TERM_NOT_DRAFT")
    dates = await client.patch(
        f"{API}/leadership-terms/{tid}", json={"end_date": "2099-12-31"}, headers=clerk
    )
    assert dates.json()["code"] == "TERM_NOT_DRAFT"
    minute = await client.patch(
        f"{API}/leadership-terms/{tid}", json={"board_minute_ref": "Kikao 1/2027"}, headers=clerk
    )
    assert minute.json()["board_minute_ref"] == "Kikao 1/2027"

    audit = await client.get(
        f"{API}/audit-logs",
        params={"entity_type": "leadership_term", "entity_id": tid},
        headers=await as_user(client, make_user, "ADMIN", mfa=True),
    )
    assert {"CREATE", "ACTIVATE", "UPDATE"} <= {e["action"] for e in audit.json()["items"]}


async def test_mid_term_changes_and_copy(client: AsyncClient, make_user: MakeUser) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    today = church_today()
    vijana = await department(client, clerk, "VIJANA")
    leader = await position(client, clerk, "LEADER", vijana)
    secretary = await position(client, clerk, "SECRETARY", vijana)
    elder = await position(client, clerk, "ELDER")
    first, second, third, fourth = [await new_member(client, clerk) for _ in range(4)]

    term = await new_term(client, clerk)
    tid = term["id"]
    lead = (await appoint(client, clerk, tid, leader, first["id"])).json()
    sec = (await appoint(client, clerk, tid, secretary, second["id"])).json()
    eld = (await appoint(client, clerk, tid, elder, third["id"])).json()
    await close_current(client, clerk)
    assert (
        await client.post(f"{API}/leadership-terms/{tid}/activate", headers=clerk)
    ).status_code == 200

    # BR-DEP-05: a replacement starts the day after the last day of the one replaced.
    url = f"{API}/appointments/{lead['id']}/end"
    future = {
        "status": "RESIGNED",
        "end_date": (today + timedelta(days=1)).isoformat(),
        "reason": "Amehama",
    }
    assert (await client.post(url, json=future, headers=clerk)).json()[
        "code"
    ] == "END_DATE_IN_FUTURE"
    no_successor = {"status": "REPLACED", "end_date": today.isoformat(), "reason": "Amehama mji"}
    assert (await client.post(url, json=no_successor, headers=clerk)).status_code == 400
    replaced = await client.post(
        url,
        json={**no_successor, "replacement_member_id": fourth["id"], "board_minute_ref": "BK 4"},
        headers=clerk,
    )
    assert replaced.status_code == 200, replaced.text
    old, new = replaced.json()
    assert (old["status"], old["end_date"], old["end_reason"]) == (
        "REPLACED",
        today.isoformat(),
        "Amehama mji",
    )
    assert (new["member_id"], new["start_date"], new["replaces_id"]) == (
        fourth["id"],
        (today + timedelta(days=1)).isoformat(),
        lead["id"],
    )
    twice = await client.post(url, json={**no_successor, "status": "RESIGNED"}, headers=clerk)
    assert twice.json()["code"] == "APPOINTMENT_NOT_ACTIVE"
    resigned = await client.post(
        f"{API}/appointments/{sec['id']}/end",
        json={"status": "RESIGNED", "end_date": today.isoformat(), "reason": "Masomo"},
        headers=clerk,
    )
    assert resigned.json()[0]["status"] == "RESIGNED"

    # BRL-09: a member who dies leaves their posts in the current term.
    status = await client.post(
        f"{API}/members/{third['id']}/status",
        json={"status": "DECEASED", "effective_date": today.isoformat(), "reason": "Amefariki"},
        headers=clerk,
    )
    assert status.status_code == 200, status.text
    history = (
        await client.get(
            f"{API}/leadership-history", params={"member_id": third["id"]}, headers=clerk
        )
    ).json()
    assert [(h["id"], h["status"], h["end_date"]) for h in history] == [
        (eld["id"], "ENDED", today.isoformat())
    ]

    # BR-DEP-06: next year's draft starts from this term as it stands.
    following = await new_term(client, clerk, start=today + timedelta(days=400))
    copied = await client.post(
        f"{API}/leadership-terms/{following['id']}/copy-from/{tid}", headers=clerk
    )
    assert copied.status_code == 200, copied.text
    body = copied.json()
    assert [(x["member_id"], x["position_id"]) for x in body["term"]["appointments"]] == [
        (fourth["id"], leader)
    ]
    assert body["term"]["appointments"][0]["start_date"] == following["start_date"]
    assert [s["reason"] for s in body["skipped"]] == ["MEMBER_NOT_ACTIVE"]
    refill = await client.post(
        f"{API}/leadership-terms/{following['id']}/copy-from/{tid}", headers=clerk
    )
    assert refill.json()["code"] == "TERM_NOT_EMPTY"

    # Activating next year's term closes this one.
    nxt = await client.post(f"{API}/leadership-terms/{following['id']}/activate", headers=clerk)
    assert nxt.status_code == 200, nxt.text
    closed = (await client.get(f"{API}/leadership-terms/{tid}", headers=clerk)).json()
    assert closed["status"] == "CLOSED"
    still = [x for x in closed["appointments"] if x["member_id"] == fourth["id"]]
    # The day before next year's term starts, but never after this term's own end.
    assert (still[0]["status"], still[0]["end_date"]) == ("ENDED", term["end_date"])
    by_department = (
        await client.get(
            f"{API}/leadership-history", params={"department_id": vijana}, headers=clerk
        )
    ).json()
    assert {following["term_year"], term["term_year"]} <= {h["term_year"] for h in by_department}
    assert (await client.get(f"{API}/leadership-history", headers=clerk)).status_code == 422
    await close_current(client, clerk)
