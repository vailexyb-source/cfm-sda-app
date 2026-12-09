"""Budgets: prepare, approve, revise, copy (step 15, BR-BUD-01..05).

Budgets stay in the shared test database and a year has at most one approved budget, so
each test takes a far-future year that has no budget yet.
"""

import random
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient

from app.core.clock import church_today
from tests.integration.conftest import MakeUser
from tests.integration.test_fund_requests_api import department
from tests.integration.test_receipts_api import API, Headers, as_user

pytestmark = pytest.mark.integration


async def fund(client: AsyncClient, headers: Headers, code: str) -> int:
    funds = (await client.get(f"{API}/fund-accounts", headers=headers)).json()
    return int(next(f["id"] for f in funds if f["code"] == code))


async def new_budget(client: AsyncClient, headers: Headers) -> dict[str, Any]:
    """A draft for a year from 2030 to 2100 that has no budget yet."""
    for _ in range(30):
        year = random.randint(2030, 2100)  # noqa: S311 - test data
        made = await client.post(f"{API}/budgets", json={"fiscal_year": year}, headers=headers)
        if made.status_code == 201:
            return dict(made.json())
        assert made.json()["code"] == "BUDGET_EXISTS", made.text
    pytest.skip("no free budget year left in the test database")


async def save(client: AsyncClient, headers: Headers, budget_id: int, lines: list[Any]) -> Any:
    return await client.put(
        f"{API}/budgets/{budget_id}/lines", json={"lines": lines}, headers=headers
    )


def income(fund_id: int, amount: str, **fields: Any) -> dict[str, Any]:
    return {"line_type": "INCOME", "fund_account_id": fund_id, "amount": amount, **fields}


def expense(department_id: int, amount: str) -> dict[str, Any]:
    return {"line_type": "EXPENSE", "department_id": department_id, "amount": amount}


async def test_prepare_approve_and_revise(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    pastor = await as_user(client, make_user, "PASTOR")
    zaka = await fund(client, treasurer, "C_ZAKA")
    makambi = await fund(client, treasurer, "C_MAKAMBI")
    local = await fund(client, treasurer, "L_SADAKA_42")
    kwaya = await department(client, treasurer, "KWAYA")

    draft = await new_budget(client, treasurer)
    bid, year = draft["id"], draft["fiscal_year"]
    assert (draft["status"], draft["revision_no"], draft["allowed"]) == ("DRAFT", 0, ["edit"])
    again = await client.post(f"{API}/budgets", json={"fiscal_year": year}, headers=treasurer)
    assert (again.status_code, again.json()["code"]) == (409, "BUDGET_EXISTS")

    lines = [
        income(zaka, "1000000"),
        income(makambi, "0", formula="PCT:C_ZAKA:4"),  # Makambi = 4% of Zaka (BR-BUD-03)
        income(local, "420000"),
        {"line_type": "INCOME", "label": "Michango ya harambee", "amount": "50000"},
        expense(kwaya, "300000"),
    ]
    saved = await save(client, treasurer, bid, lines)
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert [
        (x["fund_code"] or x["department_code"] or x["label"], x["amount"]) for x in body["lines"]
    ] == [
        ("C_ZAKA", "1000000.00"),
        ("C_MAKAMBI", "40000.00"),
        ("L_SADAKA_42", "420000.00"),
        ("Michango ya harambee", "50000.00"),
        ("KWAYA", "300000.00"),
    ]
    assert (body["conference_income"], body["local_income"], body["expense"]) == (
        "1040000.00",
        "470000.00",
        "300000.00",
    )

    url = f"{API}/budgets/{bid}"
    seen = (await client.get(url, headers=pastor)).json()
    assert seen["allowed"] == ["approve"]
    assert (await client.post(f"{url}/approve", json={}, headers=pastor)).status_code == 400
    refused = await client.post(
        f"{url}/approve", json={"board_minute_ref": "BK-1"}, headers=treasurer
    )
    assert refused.status_code == 403
    approved = await client.post(
        f"{url}/approve", json={"board_minute_ref": "Kikao 3/2026 kumb. 7"}, headers=pastor
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"
    assert approved.json()["approved_by_name"]
    assert approved.json()["board_minute_ref"] == "Kikao 3/2026 kumb. 7"
    locked = await save(client, treasurer, bid, lines)
    assert (locked.status_code, locked.json()["code"]) == (409, "BUDGET_NOT_DRAFT")

    # Changes after approval go through a revision (BR-BUD-02).
    revised = await client.post(f"{url}/revise", headers=treasurer)
    assert revised.status_code == 201, revised.text
    rev = revised.json()
    assert (rev["status"], rev["revision_no"], len(rev["lines"])) == ("DRAFT", 1, 5)
    twice = await client.post(f"{url}/revise", headers=treasurer)
    assert twice.json()["code"] == "BUDGET_DRAFT_EXISTS"
    lines[-1] = expense(kwaya, "350000")
    assert (await save(client, treasurer, rev["id"], lines)).status_code == 200
    ok = await client.post(
        f"{API}/budgets/{rev['id']}/approve",
        json={"board_minute_ref": "Kikao 5/2026"},
        headers=pastor,
    )
    assert ok.json()["status"] == "APPROVED", ok.text
    year_list = (
        await client.get(f"{API}/budgets", params={"fiscal_year": year}, headers=pastor)
    ).json()
    assert [(b["revision_no"], b["status"]) for b in year_list] == [
        (1, "APPROVED"),
        (0, "SUPERSEDED"),
    ]

    audit = await client.get(
        f"{API}/audit-logs", params={"entity_type": "budget", "entity_id": bid}, headers=pastor
    )
    assert {"CREATE", "UPDATE", "APPROVE"} <= {e["action"] for e in audit.json()["items"]}


async def test_nobody_approves_their_own_budget(client: AsyncClient, make_user: MakeUser) -> None:
    both = await as_user(client, make_user, "TREASURER", "PASTOR")
    zaka = await fund(client, both, "C_ZAKA")
    draft = await new_budget(client, both)
    url = f"{API}/budgets/{draft['id']}"
    assert draft["allowed"] == ["edit"]
    empty = await client.post(f"{url}/approve", json={"board_minute_ref": "BK"}, headers=both)
    assert empty.json()["code"] == "SELF_APPROVAL_FORBIDDEN"
    assert (await save(client, both, draft["id"], [income(zaka, "10")])).status_code == 200
    pastor = await as_user(client, make_user, "PASTOR")
    other = await new_budget(client, both)
    nothing = await client.post(
        f"{API}/budgets/{other['id']}/approve", json={"board_minute_ref": "BK"}, headers=pastor
    )
    assert nothing.json()["code"] == "BUDGET_EMPTY"


async def test_lines_are_checked(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    zaka = await fund(client, treasurer, "C_ZAKA")
    kwaya = await department(client, treasurer, "KWAYA")
    bid = (await new_budget(client, treasurer))["id"]

    async def code(lines: list[Any]) -> str:
        response = await save(client, treasurer, bid, lines)
        assert response.status_code == 422, response.text
        return str(response.json()["code"])

    assert await code([{"line_type": "EXPENSE", "amount": "1"}]) == "BUDGET_LINE_INVALID"
    assert await code([{"line_type": "INCOME", "amount": "1"}]) == "BUDGET_LINE_INVALID"
    assert await code([{"line_type": "INCOME", "department_id": kwaya, "amount": "1"}]) == (
        "BUDGET_LINE_INVALID"
    )
    assert await code([income(zaka, "1"), income(zaka, "2")]) == "BUDGET_LINE_REPEATED"
    assert await code([expense(kwaya, "1"), expense(kwaya, "2")]) == "BUDGET_LINE_REPEATED"
    assert await code([income(zaka, "0", formula="PCT:C_MAKAMBI:4")]) == "BUDGET_FORMULA_INVALID"
    bad = await save(client, treasurer, bid, [income(zaka, "-1")])
    assert bad.status_code == 400


async def test_copy_from_a_budget_or_actuals(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    zaka = await fund(client, treasurer, "C_ZAKA")
    kwaya = await department(client, treasurer, "KWAYA")
    source = await new_budget(client, treasurer)
    await save(client, treasurer, source["id"], [income(zaka, "500"), expense(kwaya, "200")])
    target = await new_budget(client, treasurer)
    url = f"{API}/budgets/{target['id']}/copy-from"

    copied = await client.post(
        f"{url}/{source['fiscal_year']}", params={"source": "budget"}, headers=treasurer
    )
    assert copied.status_code == 200, copied.text
    assert [
        (x["fund_code"] or x["department_code"], x["amount"]) for x in copied.json()["lines"]
    ] == [
        ("C_ZAKA", "500.00"),
        ("KWAYA", "200.00"),
    ]
    missing = await client.post(f"{url}/2001", params={"source": "budget"}, headers=treasurer)
    if missing.status_code != 200:  # another run may have left a 2001 budget
        assert missing.json()["code"] == "BUDGET_NOT_FOUND"

    # Last year's actuals: income per fund and spending per department, all above zero.
    year = church_today().year
    actual = await client.post(f"{url}/{year}", params={"source": "actuals"}, headers=treasurer)
    assert actual.status_code == 200, actual.text
    lines = actual.json()["lines"]
    assert all(Decimal(x["amount"]) > 0 for x in lines)
    assert all(x["fund_account_id"] or x["department_id"] for x in lines)


async def test_who_sees_budgets(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    zaka = await fund(client, treasurer, "C_ZAKA")
    kwaya = await department(client, treasurer, "KWAYA")
    afya = await department(client, treasurer, "AFYA")
    draft = await new_budget(client, treasurer)
    await save(
        client, treasurer, draft["id"], [income(zaka, "9"), expense(kwaya, "5"), expense(afya, "7")]
    )
    leader = await as_user(client, make_user, ("DEPT_LEADER", kwaya))
    seen = await client.get(f"{API}/budgets/{draft['id']}", headers=leader)
    assert seen.status_code == 200, seen.text
    # A department leader sees only their department's line, and no totals.
    assert [x["department_code"] for x in seen.json()["lines"]] == ["KWAYA"]
    assert seen.json()["expense"] == "0.00"
    clerk = await as_user(client, make_user, "CLERK")
    assert (await client.get(f"{API}/budgets", headers=clerk)).status_code == 403
    created = await client.post(f"{API}/budgets", json={"fiscal_year": 2031}, headers=leader)
    assert created.status_code == 403
