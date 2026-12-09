"""Fund requests: the Fomu ya Maombi ya Fedha approval chain (step 12, BR-EXP-01..04)."""

from typing import Any

import pytest
from httpx import AsyncClient

from tests.integration.conftest import MakeUser
from tests.integration.test_receipts_api import API, Headers, as_user

pytestmark = pytest.mark.integration


async def department(client: AsyncClient, headers: Headers, code: str) -> int:
    departments = (await client.get(f"{API}/departments", headers=headers)).json()
    return int(next(d["id"] for d in departments if d["code"] == code))


async def new_request(
    client: AsyncClient, headers: Headers, department_id: int, amount: str = "150000", **fields: Any
) -> dict[str, Any]:
    body = {
        "department_id": department_id,
        "amount_requested": amount,
        "purpose": "Kununua spika mpya za kwaya",
        **fields,
    }
    response = await client.post(f"{API}/fund-requests", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return dict(response.json())


async def step(
    client: AsyncClient, headers: Headers, request_id: int, action: str, body: dict[str, Any]
) -> Any:
    return await client.post(
        f"{API}/fund-requests/{request_id}/{action}", json=body, headers=headers
    )


async def test_the_whole_chain(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    kwaya = await department(client, treasurer, "KWAYA")
    leader = await as_user(client, make_user, ("DEPT_LEADER", kwaya))
    elder = await as_user(client, make_user, ("ELDER", kwaya))
    pastor = await as_user(client, make_user, "PASTOR")

    made = await new_request(client, leader, kwaya, needed_by="2099-01-31")
    rid = made["id"]
    assert made["status"] == "SUBMITTED"
    assert made["request_no"].startswith("FR-")
    assert made["department_name_sw"] == "Kwaya"
    assert [a["step"] for a in made["actions"]] == ["SUBMIT"]
    assert made["allowed"] == ["cancel"]  # the applicant can only withdraw it
    assert made["context"] is None  # fund balances are for the treasurer and approvers

    # The department's elder sees it waiting and approves.
    todo = await client.get(f"{API}/fund-requests", params={"awaiting": True}, headers=elder)
    assert rid in [r["id"] for r in todo.json()["items"]]
    seen = (await client.get(f"{API}/fund-requests/{rid}", headers=elder)).json()
    assert seen["allowed"] == ["dept_approve", "dept_reject"]
    early = await step(client, pastor, rid, "final-approve", {"amount_approved": "1000"})
    assert (early.status_code, early.json()["code"]) == (409, "REQUEST_STATE_INVALID")
    approved = await step(client, elder, rid, "dept-approve", {"comment": "Inahitajika"})
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "DEPT_APPROVED"

    # The treasurer sees the fund balances and says the money is not there yet...
    checking = (await client.get(f"{API}/fund-requests/{rid}", headers=treasurer)).json()
    assert checking["allowed"] == ["funds_check"]
    assert checking["context"]["local_funds"]
    assert any(f["code"] == "L_KWAYA" for f in checking["context"]["local_funds"])
    none = await step(client, treasurer, rid, "funds-check", {"available": False})
    assert (none.json()["status"], none.json()["funds_available"]) == ("FUNDS_UNAVAILABLE", False)
    # ...and checks again later (the same treasurer may re-check).
    later = await step(client, treasurer, rid, "funds-check", {"available": True, "comment": "Ipo"})
    assert later.json()["status"] == "FUNDS_CONFIRMED"

    # The pastor approves less than was asked, never more.
    too_much = await step(client, pastor, rid, "final-approve", {"amount_approved": "150000.01"})
    assert too_much.json()["code"] == "APPROVED_ABOVE_REQUESTED"
    final = await step(client, pastor, rid, "final-approve", {"amount_approved": "120000"})
    assert final.status_code == 200, final.text
    body = final.json()
    assert (body["status"], body["amount_approved"]) == ("APPROVED", "120000.00")
    assert [(a["step"], a["decision"]) for a in body["actions"]] == [
        ("SUBMIT", "DONE"),
        ("DEPT_APPROVAL", "APPROVED"),
        ("FUNDS_CHECK", "UNAVAILABLE"),
        ("FUNDS_CHECK", "AVAILABLE"),
        ("FINAL_APPROVAL", "APPROVED"),
    ]
    assert body["actions"][1]["comment"] == "Inahitajika"
    cancel = await step(client, leader, rid, "cancel", {})
    assert cancel.json()["code"] == "REQUEST_STATE_INVALID"  # too late to withdraw

    audit = await client.get(
        f"{API}/audit-logs",
        params={"entity_type": "fund_request", "entity_id": rid},
        headers=pastor,
    )
    assert {"CREATE", "DEPT_APPROVE", "FUNDS_CHECK", "FINAL_APPROVE"} <= {
        e["action"] for e in audit.json()["items"]
    }


async def test_nobody_approves_their_own_request(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    vijana = await department(client, treasurer, "VIJANA")
    # A pastor who is also the youth elder enters a request: neither approval is theirs.
    both = await as_user(client, make_user, "PASTOR", ("ELDER", vijana), "TREASURER")
    rid = (await new_request(client, both, vijana))["id"]
    own = await step(client, both, rid, "dept-approve", {})
    assert (own.status_code, own.json()["code"]) == (422, "SELF_APPROVAL_FORBIDDEN")

    elder = await as_user(client, make_user, ("ELDER", vijana))
    assert (await step(client, elder, rid, "dept-approve", {})).status_code == 200
    assert (await step(client, both, rid, "funds-check", {"available": True})).status_code == 200
    own_final = await step(client, both, rid, "final-approve", {"amount_approved": "100"})
    assert own_final.json()["code"] == "SELF_APPROVAL_FORBIDDEN"


async def test_the_one_who_did_a_step_cannot_do_the_next(
    client: AsyncClient, make_user: MakeUser
) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    afya = await department(client, treasurer, "AFYA")
    elder_and_treasurer = await as_user(client, make_user, ("ELDER", afya), "TREASURER")
    pastor = await as_user(client, make_user, "PASTOR", "TREASURER")
    rid = (await new_request(client, treasurer, afya, requester_name="Mama Rehema"))["id"]
    assert (await step(client, elder_and_treasurer, rid, "dept-approve", {})).status_code == 200
    next_step = await step(client, elder_and_treasurer, rid, "funds-check", {"available": True})
    assert next_step.json()["code"] == "CONSECUTIVE_STEP_FORBIDDEN"
    assert (await step(client, pastor, rid, "funds-check", {"available": True})).status_code == 200
    again = await step(client, pastor, rid, "final-approve", {"amount_approved": "100"})
    assert again.json()["code"] == "CONSECUTIVE_STEP_FORBIDDEN"


async def test_rejections_need_a_reason_and_withdrawal_is_for_the_applicant(
    client: AsyncClient, make_user: MakeUser
) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    elimu = await department(client, treasurer, "ELIMU")
    leader = await as_user(client, make_user, ("DEPT_LEADER", elimu))
    elder = await as_user(client, make_user, ("ELDER", elimu))
    first = (await new_request(client, leader, elimu))["id"]
    assert (await step(client, elder, first, "dept-reject", {})).status_code == 400
    rejected = await step(client, elder, first, "dept-reject", {"comment": "Haikupangwa"})
    assert rejected.json()["status"] == "REJECTED"

    second = (await new_request(client, leader, elimu))["id"]
    assert (await step(client, elder, second, "cancel", {})).status_code == 403
    withdrawn = await step(client, leader, second, "cancel", {"comment": "Tumepata msaada"})
    assert withdrawn.json()["status"] == "CANCELLED"


async def test_who_sees_and_creates_what(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    kwaya = await department(client, treasurer, "KWAYA")
    afya = await department(client, treasurer, "AFYA")
    leader = await as_user(client, make_user, ("DEPT_LEADER", kwaya))
    other_leader = await as_user(client, make_user, ("DEPT_LEADER", afya))
    clerk = await as_user(client, make_user, "CLERK")

    refused = await client.post(
        f"{API}/fund-requests",
        json={"department_id": afya, "amount_requested": "100", "purpose": "Dawa"},
        headers=leader,
    )
    assert refused.status_code == 403  # only for their own department
    rid = (await new_request(client, leader, kwaya))["id"]
    assert (await client.get(f"{API}/fund-requests/{rid}", headers=other_leader)).status_code == 404
    listed = await client.get(f"{API}/fund-requests", headers=other_leader)
    assert rid not in [r["id"] for r in listed.json()["items"]]
    assert (await client.get(f"{API}/fund-requests/{rid}", headers=treasurer)).status_code == 200
    assert (await client.get(f"{API}/fund-requests", headers=clerk)).status_code == 403

    past = await client.post(
        f"{API}/fund-requests",
        json={
            "department_id": kwaya,
            "amount_requested": "100",
            "purpose": "Nyimbo",
            "needed_by": "2001-01-01",
        },
        headers=leader,
    )
    assert past.json()["code"] == "NEEDED_BY_IN_PAST"
