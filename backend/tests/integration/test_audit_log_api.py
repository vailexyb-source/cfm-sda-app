"""The audit log screen's API (step 32, Security §7): names, filters, facets, export."""

import io
from datetime import timedelta

import pytest
from httpx import AsyncClient
from openpyxl import load_workbook

from app.core.clock import church_today
from app.core.exports import XLSX
from tests.integration.conftest import MakeUser, bearer, login

pytestmark = pytest.mark.integration

API = "/api/v1"
URL = f"{API}/audit-logs"


async def test_the_log_names_who_did_what_and_filters_and_exports(
    client: AsyncClient, make_user: MakeUser
) -> None:
    admin_user = await make_user("ADMIN", mfa=True)
    admin = bearer(await login(client, admin_user))
    created = await client.post(
        f"{API}/users",
        json={"username": f"audit_{admin_user.id}", "full_name": "Mtumiaji wa Majaribio"},
        headers=admin,
    )
    assert created.status_code == 201, created.text
    new_id = str(created.json()["user"]["id"])
    today = church_today()
    mine = {"user_id": admin_user.id, "entity_type": "user", "entity_id": new_id}

    found = (await client.get(URL, params=mine, headers=admin)).json()
    assert found["total"] == 1
    entry = found["items"][0]
    assert entry["action"] == "CREATE"
    assert (entry["username"], entry["user_name"]) == (
        admin_user.username,
        f"Test {admin_user.username}",
    )
    assert entry["after_data"]["username"] == f"audit_{admin_user.id}"

    # Days are church days: today holds it, tomorrow does not.
    same_day = {**mine, "date_from": str(today), "date_to": str(today)}
    assert (await client.get(URL, params=same_day, headers=admin)).json()["total"] == 1
    later = {**mine, "date_from": str(today + timedelta(1))}
    assert (await client.get(URL, params=later, headers=admin)).json()["total"] == 0
    backwards = await client.get(
        URL, params={"date_from": str(today), "date_to": str(today - timedelta(1))}, headers=admin
    )
    assert backwards.json()["code"] == "PERIOD_INVALID"

    facets = (await client.get(f"{URL}/facets", headers=admin)).json()
    assert {"CREATE", "LOGIN"} <= set(facets["actions"])
    assert "user" in facets["entity_types"]
    assert {
        "id": admin_user.id,
        "full_name": f"Test {admin_user.username}",
        "username": admin_user.username,
    } in facets["users"]

    excel = await client.get(f"{URL}/export", params=mine, headers=admin)
    assert excel.status_code == 200, excel.text
    assert excel.headers["content-type"].startswith(XLSX)
    sheet = load_workbook(io.BytesIO(excel.content)).active
    assert sheet is not None
    rows = list(sheet.iter_rows(values_only=True))
    assert rows[0][:4] == ("Time", "User", "Username", "Action")
    assert rows[1][2:6] == (admin_user.username, "CREATE", "user", new_id)
    assert f"audit_{admin_user.id}" in str(rows[1][7])

    exported = await client.get(
        URL, params={"user_id": admin_user.id, "entity_type": "audit_log"}, headers=admin
    )
    entry = exported.json()["items"][0]
    assert entry["action"] == "EXPORT"
    assert entry["after_data"]["entity_id"] == new_id
    assert entry["after_data"]["rows"] == 1


async def test_only_admin_pastor_and_auditor_read_the_log(
    client: AsyncClient, make_user: MakeUser
) -> None:
    clerk = bearer(await login(client, await make_user("CLERK")))
    treasurer = bearer(await login(client, await make_user("TREASURER", mfa=True)))
    auditor = bearer(await login(client, await make_user("AUDITOR")))
    for headers in (clerk, treasurer):
        assert (await client.get(URL, headers=headers)).status_code == 403
        assert (await client.get(f"{URL}/export", headers=headers)).status_code == 403
    assert (await client.get(f"{URL}/facets", headers=auditor)).status_code == 200
    # The whole log is too large to download at once in a used database: refused, not cut.
    every = await client.get(f"{URL}/export", headers=auditor)
    assert every.status_code in (200, 422)
    if every.status_code == 422:
        assert every.json()["code"] == "EXPORT_TOO_LARGE"
