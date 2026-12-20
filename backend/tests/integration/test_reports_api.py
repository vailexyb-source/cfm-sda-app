"""Taarifa ya Mwezi (step 9).

Batches are committed and other tests add their own on random dates, so a month may
already hold money: the test compares the report before and after its own batches.
"""

import io
import os
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from openpyxl import load_workbook

from tests.integration.conftest import MakeUser, bearer, login
from tests.integration.test_banking_api import account, checked_batch, deposit
from tests.integration.test_receipts_api import API, Headers, as_user, past_saturday

pytestmark = pytest.mark.integration

URL = f"{API}/reports/monthly-conference"


async def report(client: AsyncClient, headers: Headers, year: int, month: int) -> dict[str, Any]:
    response = await client.get(URL, params={"year": year, "month": month}, headers=headers)
    assert response.status_code == 200, response.text
    return dict(response.json())


def line(section: dict[str, Any], code: str, week: int) -> Decimal:
    for item in section["lines"]:
        if item["code"] == code:
            return Decimal(item["weeks"][week])
    return Decimal(0)


def at(values: list[str], week: int) -> Decimal:
    return Decimal(values[week])


async def test_monthly_conference_report(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER")
    deacon = await as_user(client, make_user, "HEAD_DEACON")
    pastor = await as_user(client, make_user, "PASTOR")
    saturday = past_saturday()
    year, month = saturday.year, saturday.month
    before = await report(client, pastor, year, month)
    week = before["weeks"].index(saturday.isoformat())
    assert len(before["weeks"]) in (4, 5)

    # A Sabbath-day batch, a midweek batch of the same week (it may fall in the previous
    # month: it still counts in this Saturday's week), and one not yet posted.
    first = await checked_batch(client, deacon, treasurer, saturday, "10000")  # 5,800 / 4,200
    await checked_batch(client, deacon, treasurer, saturday - timedelta(days=3), "1000")
    waiting = await checked_batch(client, deacon, treasurer, saturday, "700", post=False)
    trust = await account(client, treasurer, "CONFERENCE")
    made = await client.post(
        f"{API}/deposits",
        json=deposit(trust, saturday + timedelta(days=2), {first["id"]: "5000"}),
        headers=treasurer,
    )
    assert made.status_code == 201, made.text

    after = await report(client, pastor, year, month)
    assert after["weeks"] == before["weeks"]
    c0, c1 = before["conference"], after["conference"]
    l0, l1 = before["local"], after["local"]
    assert line(c1, "C_SADAKA_58", week) - line(c0, "C_SADAKA_58", week) == Decimal("6380")
    assert line(l1, "L_SADAKA_42", week) - line(l0, "L_SADAKA_42", week) == Decimal("4620")
    assert at(c1["collected"], week) - at(c0["collected"], week) == Decimal("6380")
    assert at(c1["banked"], week) - at(c0["banked"], week) == Decimal("5000")
    assert at(c1["difference"], week) - at(c0["difference"], week) == Decimal("1380")
    assert at(l1["banked"], week) == at(l0["banked"], week)
    assert Decimal(after["income_total"]) - Decimal(before["income_total"]) == Decimal("11000")
    # The not-posted batch is listed, not counted.
    pending = {b["batch_id"]: b["status"] for b in after["pending_batches"]}
    assert pending[waiting["id"]] == "VERIFIED"

    # Totals add up inside the report.
    for section in (c1, l1):
        for i in range(len(after["weeks"])):
            parts = sum((Decimal(x["weeks"][i]) for x in section["lines"]), Decimal(0))
            assert parts == Decimal(section["collected"][i])
        assert Decimal(section["difference_total"]) == Decimal(
            section["collected_total"]
        ) - Decimal(section["banked_total"])
    assert Decimal(after["income_total"]) == Decimal(c1["collected_total"]) + Decimal(
        l1["collected_total"]
    )

    # Excel: the same figures, values only.
    xlsx = await client.get(
        URL, params={"year": year, "month": month, "format": "xlsx"}, headers=pastor
    )
    assert xlsx.status_code == 200, xlsx.text
    assert xlsx.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert f"taarifa-ya-mwezi-{year}-{month:02d}.xlsx" in xlsx.headers["content-disposition"]
    sheet = load_workbook(io.BytesIO(xlsx.content)).active
    assert sheet is not None
    labels = {row[0].value: row for row in sheet.iter_rows() if row[0].value}
    income_row = labels["JUMLA YA MAPATO (AMANA + MAHALIA)"]
    assert Decimal(str(income_row[len(after["weeks"]) + 1].value)) == Decimal(after["income_total"])

    # PDF: printed where WeasyPrint's libraries are installed (CI, the server).
    pdf = await client.get(
        URL, params={"year": year, "month": month, "format": "pdf"}, headers=pastor
    )
    if pdf.status_code == 503 and not os.environ.get("REQUIRE_PDF"):
        assert pdf.json()["code"] == "PDF_UNAVAILABLE"
    else:
        assert pdf.status_code == 200, pdf.text
        assert pdf.headers["content-type"] == "application/pdf"
        assert pdf.content.startswith(b"%PDF")


async def test_monthly_conference_access(client: AsyncClient, make_user: MakeUser) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    leader = await as_user(client, make_user, ("DEPT_LEADER", 6))
    auditor = await as_user(client, make_user, "AUDITOR")
    params = {"year": 2024, "month": 3}
    # The clerk has no financial reports; a department leader's grant is for one
    # department only, and this report covers the whole church.
    assert (await client.get(URL, params=params, headers=clerk)).status_code == 403
    assert (await client.get(URL, params=params, headers=leader)).status_code == 403
    assert (await client.get(URL, params=params, headers=auditor)).status_code == 200
    bad = await client.get(URL, params={"year": 2024, "month": 13}, headers=auditor)
    assert bad.status_code == 400


async def test_report_download_is_audited(client: AsyncClient, make_user: MakeUser) -> None:
    pastor_user = await make_user("PASTOR", mfa=True)
    pastor = bearer(await login(client, pastor_user))
    response = await client.get(
        URL, params={"year": 2024, "month": 2, "format": "xlsx"}, headers=pastor
    )
    assert response.status_code == 200
    log = await client.get(
        f"{API}/audit-logs",
        params={"user_id": pastor_user.id, "entity_type": "report"},
        headers=pastor,
    )
    assert log.status_code == 200, log.text
    entries = log.json()["items"]
    assert entries[0]["action"] == "EXPORT"
    assert entries[0]["after_data"] == {
        "report": "monthly-conference",
        "year": 2024,
        "month": 2,
        "format": "xlsx",
    }


async def test_signers_are_named_from_leadership_and_profile(
    client: AsyncClient, make_user: MakeUser
) -> None:
    """G29: the Treasurer and Head Elder come from the current term, the Pastor from the
    church profile; a name nobody has recorded is None, so the line stays blank."""
    admin = await as_user(client, make_user, "ADMIN")
    auditor = await as_user(client, make_user, "AUDITOR")
    clerk = await as_user(client, make_user, "CLERK")
    profile = (await client.get(f"{API}/church-profile", headers=admin)).json()
    body = {k: profile[k] for k in profile if k not in {"currency_code", "updated_at"}}

    named = await client.put(
        f"{API}/church-profile", json={**body, "pastor_name": "Mch. Daudi Mollel"}, headers=admin
    )
    try:
        assert named.status_code == 200, named.text
        assert named.json()["pastor_name"] == "Mch. Daudi Mollel"
        report = (await client.get(URL, params={"year": 2024, "month": 3}, headers=auditor)).json()
        signers = {s["role"]: s["name"] for s in report["signers"]}
        assert list(signers) == ["Mhazini", "Mzee wa Kanisa", "Mchungaji"]
        assert signers["Mchungaji"] == "Mch. Daudi Mollel"

        register = (
            await client.get(
                f"{API}/reports/membership", params={"type": "register"}, headers=clerk
            )
        ).json()
        assert {s["role"]: s["name"] for s in register["signers"]}["Mchungaji"] == (
            "Mch. Daudi Mollel"
        )

        cleared = await client.put(
            f"{API}/church-profile", json={**body, "pastor_name": None}, headers=admin
        )
        assert cleared.json()["pastor_name"] is None
        report = (await client.get(URL, params={"year": 2024, "month": 3}, headers=auditor)).json()
        assert {s["role"]: s["name"] for s in report["signers"]}["Mchungaji"] is None
    finally:
        restored = await client.put(f"{API}/church-profile", json=body, headers=admin)
        assert restored.status_code == 200
