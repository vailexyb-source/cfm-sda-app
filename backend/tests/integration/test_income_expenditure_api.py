"""Income & Expenditure vs Budget, year to date (step 16, BR-RPT-04, BRL-13).

The shared test database keeps every batch, so actuals are compared before and after
posting; the budget side uses a far-future year with its own approved budget.
"""

import io
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from openpyxl import load_workbook

from tests.integration.conftest import MakeUser, bearer, login
from tests.integration.test_banking_api import checked_batch
from tests.integration.test_budgets_api import expense, fund, income, new_budget, save
from tests.integration.test_fund_requests_api import department
from tests.integration.test_receipts_api import API, Headers, as_user, past_saturday

pytestmark = pytest.mark.integration

URL = f"{API}/reports/income-expenditure-budget"
D = Decimal


async def report(client: AsyncClient, headers: Headers, year: int, month: int) -> dict[str, Any]:
    response = await client.get(URL, params={"year": year, "month": month}, headers=headers)
    assert response.status_code == 200, response.text
    return dict(response.json())


def find(section: dict[str, Any], key: str) -> dict[str, Any]:
    return next(x for x in section["lines"] if (x["code"] or x["name_sw"]) == key)


async def test_budget_to_date(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    pastor = await as_user(client, make_user, "PASTOR")
    zaka = await fund(client, treasurer, "C_ZAKA")
    kwaya = await department(client, treasurer, "KWAYA")
    draft = await new_budget(client, treasurer)
    year = draft["fiscal_year"]

    # No approved budget yet: the report still lists every line, with a zero budget.
    empty = await report(client, pastor, year, 12)
    assert empty["budget"] is None
    assert D(find(empty["conference"], "C_ZAKA")["budget_ytd"]) == 0

    lines = [
        income(zaka, "1200000"),
        {"line_type": "INCOME", "label": "Harambee ya jengo", "amount": "60000"},
        expense(kwaya, "120000"),
    ]
    assert (await save(client, treasurer, draft["id"], lines)).status_code == 200
    approved = await client.post(
        f"{API}/budgets/{draft['id']}/approve", json={"board_minute_ref": "BK-9"}, headers=pastor
    )
    assert approved.status_code == 200, approved.text

    # December of year Y always falls in fiscal year Y, whatever month it starts in.
    body = await report(client, pastor, year, 12)
    start = int(body["fiscal_start"][5:7])
    m = 12 - start + 1
    assert (body["fiscal_year"], body["months_elapsed"]) == (year, m)
    assert body["through"] == f"{year}-12-31"
    assert body["budget"] == {"id": draft["id"], "revision_no": 0, "board_minute_ref": "BK-9"}
    z = find(body["conference"], "C_ZAKA")
    assert (D(z["budget_annual"]), D(z["budget_ytd"])) == (D(1200000), D(100000 * m))
    assert D(z["variance"]) == D(z["actual"]) - D(100000 * m)  # income: actual - budget
    k = find(body["expense"], "KWAYA")
    assert D(k["budget_ytd"]) == D(10000 * m)
    assert D(k["variance"]) == D(10000 * m) - D(k["actual"])  # spending: budget - actual
    named = find(body["local"], "Harambee ya jengo")
    assert (named["code"], D(named["budget_ytd"])) == (None, D(5000 * m))
    for key in ("conference", "local", "expense"):
        section = body[key]
        for field in ("actual", "budget_annual", "budget_ytd", "variance"):
            assert D(section[field]) == sum((D(x[field]) for x in section["lines"]), D(0))
    assert D(body["balance"]) == D(body["local"]["actual"]) - D(body["expense"]["actual"])


async def test_actuals_and_downloads(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    deacon = await as_user(client, make_user, "HEAD_DEACON")
    pastor = await as_user(client, make_user, "PASTOR")
    saturday = past_saturday()
    year, month = saturday.year, saturday.month
    before = await report(client, pastor, year, month)
    await checked_batch(client, deacon, treasurer, saturday, "10000")  # 5,800 / 4,200
    await checked_batch(client, deacon, treasurer, saturday, "500", post=False)
    after = await report(client, pastor, year, month)

    def delta(key: str) -> Decimal:
        return D(after[key]["actual"]) - D(before[key]["actual"])

    assert (delta("conference"), delta("local"), delta("expense")) == (D(5800), D(4200), D(0))
    assert D(after["balance"]) - D(before["balance"]) == D(4200)

    xlsx = await client.get(
        URL, params={"year": year, "month": month, "format": "xlsx"}, headers=pastor
    )
    assert xlsx.status_code == 200, xlsx.text
    assert f"mapato-na-matumizi-{year}-{month:02d}.xlsx" in xlsx.headers["content-disposition"]
    sheet = load_workbook(io.BytesIO(xlsx.content)).active
    assert sheet is not None
    totals = [r[1].value for r in sheet.iter_rows() if r[0].value == "JUMLA"]
    assert [D(str(t)) for t in totals] == [
        D(after[k]["actual"]) for k in ("conference", "local", "expense")
    ]


async def test_download_is_audited(client: AsyncClient, make_user: MakeUser) -> None:
    pastor_user = await make_user("PASTOR", mfa=True)
    pastor = bearer(await login(client, pastor_user))
    got = await client.get(URL, params={"year": 2024, "month": 2, "format": "xlsx"}, headers=pastor)
    assert got.status_code == 200, got.text
    log = await client.get(
        f"{API}/audit-logs",
        params={"user_id": pastor_user.id, "entity_type": "report"},
        headers=pastor,
    )
    assert log.status_code == 200, log.text
    entry = log.json()["items"][0]
    assert (entry["action"], entry["after_data"]) == (
        "EXPORT",
        {"report": "income-expenditure-budget", "year": 2024, "month": 2, "format": "xlsx"},
    )


async def test_access(client: AsyncClient, make_user: MakeUser) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    leader = await as_user(client, make_user, ("DEPT_LEADER", 6))
    for headers in (clerk, leader):
        got = await client.get(URL, params={"year": 2026, "month": 1}, headers=headers)
        assert got.status_code == 403, got.text
    pastor = await as_user(client, make_user, "PASTOR")
    bad = await client.get(URL, params={"year": 2026, "month": 13}, headers=pastor)
    assert bad.status_code == 400
