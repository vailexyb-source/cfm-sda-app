"""Membership transfers in and out (step 19, BR-TRF-01..07)."""

from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from app.core.clock import church_today
from tests.integration.conftest import MakeUser
from tests.integration.test_leadership_api import appoint, close_current, new_term, position
from tests.integration.test_members_api import as_user, new_member, unique

pytestmark = pytest.mark.integration

API = "/api/v1"
Headers = dict[str, str]
TODAY = church_today()


def day(offset: int) -> str:
    return (TODAY + timedelta(days=offset)).isoformat()


async def other_church(client: AsyncClient, clerk: Headers) -> dict[str, Any]:
    made = await client.post(
        f"{API}/churches",
        json={
            "name": unique("Kanisa "),
            "district_name": "Arusha Mjini",
            "conference_name": "NETC",
        },
        headers=clerk,
    )
    assert made.status_code == 201, made.text
    return dict(made.json())


async def step(client: AsyncClient, clerk: Headers, tid: int, name: str, **body: Any) -> Any:
    return await client.post(f"{API}/transfers/{tid}/{name}", json=body, headers=clerk)


async def test_transfer_out_from_request_to_completion(
    client: AsyncClient, make_user: MakeUser
) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    pastor = await as_user(client, make_user, "PASTOR", mfa=True)
    treasurer = await as_user(client, make_user, "TREASURER", mfa=True)
    church = await other_church(client, clerk)
    member = await new_member(client, clerk, marital_status="MARRIED", baptism_date="2001-04-07")

    # The clerk named in the current term signs the letter; the member leads the choir.
    await close_current(client, clerk)
    term = await new_term(client, clerk)
    clerk_member = await new_member(client, clerk)
    await appoint(
        client, clerk, term["id"], await position(client, clerk, "CLERK"), clerk_member["id"]
    )
    kwaya = (await client.get(f"{API}/departments", headers=clerk)).json()
    kwaya_id = next(d["id"] for d in kwaya if d["code"] == "KWAYA")
    await appoint(
        client, clerk, term["id"], await position(client, clerk, "LEADER", kwaya_id), member["id"]
    )
    assert (
        await client.post(f"{API}/leadership-terms/{term['id']}/activate", headers=clerk)
    ).status_code == 200

    body = {
        "member_id": member["id"],
        "other_church_id": church["id"],
        "request_date": day(-20),
        "reason": "Amehamia Arusha kikazi",
    }
    assert (
        await client.post(f"{API}/transfers/out", json=body, headers=treasurer)
    ).status_code == 403
    made = await client.post(f"{API}/transfers/out", json=body, headers=clerk)
    assert made.status_code == 201, made.text
    t = made.json()
    assert (t["status"], t["direction"], t["allowed"]) == (
        "REQUESTED",
        "OUT",
        ["approve", "reject", "cancel"],
    )
    again = await client.post(f"{API}/transfers/out", json=body, headers=clerk)
    assert (again.status_code, again.json()["code"]) == (409, "TRANSFER_OPEN")
    tid = t["id"]

    early = await step(
        client, clerk, tid, "approve", board_vote_date=day(-30), board_minute_ref="B1"
    )
    assert early.json()["code"] == "BOARD_VOTE_DATE_TOO_EARLY"
    skip = await step(client, clerk, tid, "complete", completed_date=day(0))
    assert (skip.status_code, skip.json()["code"]) == (409, "TRANSFER_WRONG_STATUS")
    approved = await step(
        client, clerk, tid, "approve", board_vote_date=day(-10), board_minute_ref="Bodi 7/2026"
    )
    assert approved.status_code == 200, approved.text
    letter_no = approved.json()["letter_no"]
    assert letter_no.startswith(f"BU-{(TODAY - timedelta(days=10)).year}-")
    assert "letter" in approved.json()["allowed"]

    # BR-TRF-03: still active until the receiving church confirms.
    seen = (await client.get(f"{API}/members/{member['id']}", headers=pastor)).json()
    assert seen["membership_status"] == "ACTIVE"

    letter = await client.get(f"{API}/transfers/{tid}/letter.pdf", headers=clerk)
    if letter.status_code == 503:
        assert letter.json()["code"] == "PDF_UNAVAILABLE"  # no Pango on this machine
    else:
        assert (letter.status_code, letter.headers["content-type"]) == (200, "application/pdf")
        assert letter.content.startswith(b"%PDF")

    sent = await step(client, clerk, tid, "send-letter", letter_date=day(-8))
    assert sent.json()["status"] == "LETTER_SENT", sent.text
    done = await step(client, clerk, tid, "complete", completed_date=day(-1))
    assert done.status_code == 200, done.text
    assert (done.json()["status"], done.json()["member_status"]) == ("COMPLETED", "TRANSFERRED_OUT")

    profile = (await client.get(f"{API}/members/{member['id']}", headers=pastor)).json()
    moved = [h for h in profile["status_history"] if h["to_status"] == "TRANSFERRED_OUT"]
    assert [(h["effective_date"], h["board_minute_ref"]) for h in moved] == [
        (day(-1), "Bodi 7/2026")
    ]
    posts = (
        await client.get(
            f"{API}/leadership-history", params={"member_id": member["id"]}, headers=pastor
        )
    ).json()
    assert [(p["status"], p["end_date"]) for p in posts] == [("ENDED", day(-1))]

    # BR-TRF-07: the history on the profile; readable by member readers only.
    history = await client.get(
        f"{API}/transfers", params={"member_id": member["id"]}, headers=pastor
    )
    assert [(h["id"], h["letter_no"], h["allowed"]) for h in history.json()] == [
        (tid, letter_no, [])
    ]
    deacon = await as_user(client, make_user, "HEAD_DEACON", mfa=True)
    assert (await client.get(f"{API}/transfers", headers=deacon)).status_code == 403
    await close_current(client, clerk)


async def test_transfer_in_of_a_new_person(client: AsyncClient, make_user: MakeUser) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    church = await other_church(client, clerk)
    body = {
        "new_member": {"first_name": unique("Rehema"), "last_name": "Massawe", "gender": "F"},
        "other_church_id": church["id"],
        "request_date": day(-14),
    }
    made = await client.post(f"{API}/transfers/in", json=body, headers=clerk)
    assert made.status_code == 201, made.text
    t = made.json()
    assert (t["direction"], t["member_status"], t["allowed"]) == (
        "IN",
        "NON_MEMBER",
        ["complete", "reject", "cancel"],
    )
    assert (
        await step(client, clerk, t["id"], "approve", board_vote_date=day(0), board_minute_ref="B")
    ).status_code == 409

    voted = await step(
        client,
        clerk,
        t["id"],
        "complete",
        completed_date=day(-2),
        board_minute_ref="Bodi 8/2026",
        letter_no="KAN/UH/45",
        letter_date=day(-10),
    )
    assert voted.status_code == 200, voted.text
    assert (voted.json()["status"], voted.json()["member_status"]) == ("COMPLETED", "ACTIVE")
    member = (await client.get(f"{API}/members/{t['member_id']}", headers=clerk)).json()
    assert (member["join_method"], member["join_date"], member["previous_church"]["id"]) == (
        "TRANSFER_IN",
        day(-2),
        church["id"],
    )
    history = (await client.get(f"{API}/members/{t['member_id']}/history", headers=clerk)).json()
    assert "STATUS_CHANGE" in {h["action"] for h in history}


async def test_transfer_in_rules_and_closing(client: AsyncClient, make_user: MakeUser) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    church = await other_church(client, clerk)
    active = await new_member(client, clerk)
    adherent = await new_member(client, clerk, membership_status="NON_MEMBER")
    base = {"other_church_id": church["id"], "request_date": day(-3)}

    already = await client.post(
        f"{API}/transfers/in", json={**base, "member_id": active["id"]}, headers=clerk
    )
    assert already.json()["code"] == "MEMBER_ALREADY_ACTIVE"
    both = {
        **base,
        "member_id": adherent["id"],
        "new_member": {"first_name": "A", "last_name": "B", "gender": "M"},
    }
    assert (await client.post(f"{API}/transfers/in", json=both, headers=clerk)).status_code == 400
    future = await client.post(
        f"{API}/transfers/in",
        json={**base, "member_id": adherent["id"], "request_date": day(1)},
        headers=clerk,
    )
    assert future.json()["code"] == "REQUEST_DATE_IN_FUTURE"

    made = (
        await client.post(
            f"{API}/transfers/in", json={**base, "member_id": adherent["id"]}, headers=clerk
        )
    ).json()
    assert (await step(client, clerk, made["id"], "reject", reason="")).status_code == 400
    rejected = await step(
        client, clerk, made["id"], "reject", reason="Barua haikufika", board_minute_ref="B9"
    )
    assert (rejected.json()["status"], rejected.json()["close_reason"]) == (
        "REJECTED",
        "Barua haikufika",
    )
    assert rejected.json()["member_status"] == "NON_MEMBER"
    late = await step(client, clerk, made["id"], "cancel", reason="Amebadili nia")
    assert late.json()["code"] == "TRANSFER_WRONG_STATUS"

    # A closed transfer frees the member for a new one; an out-transfer can be withdrawn.
    out = (
        await client.post(
            f"{API}/transfers/out", json={**base, "member_id": active["id"]}, headers=clerk
        )
    ).json()
    approved = await step(
        client, clerk, out["id"], "approve", board_vote_date=day(-1), board_minute_ref="B10"
    )
    assert approved.json()["status"] == "BOARD_APPROVED"
    assert (await step(client, clerk, out["id"], "reject", reason="Bodi")).json()[
        "code"
    ] == "TRANSFER_WRONG_STATUS"
    cancelled = await step(client, clerk, out["id"], "cancel", reason="Amebaki Dar es Salaam")
    assert cancelled.json()["status"] == "CANCELLED"
    open_list = (
        await client.get(f"{API}/transfers", params={"open_only": True}, headers=clerk)
    ).json()
    assert out["id"] not in {x["id"] for x in open_list}
    nolater = await client.get(f"{API}/transfers/{out['id']}/letter.pdf", headers=clerk)
    assert (nolater.status_code, nolater.json()["code"]) == (409, "TRANSFER_NO_LETTER")

    audit = await client.get(
        f"{API}/audit-logs",
        params={"entity_type": "membership_transfer", "entity_id": out["id"]},
        headers=await as_user(client, make_user, "ADMIN", mfa=True),
    )
    assert {"CREATE", "APPROVE", "CANCEL"} <= {e["action"] for e in audit.json()["items"]}
