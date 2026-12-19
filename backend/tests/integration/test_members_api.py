"""Church profile, departments, members and households through the HTTP API (step 5).

Members cannot be deleted by the app account, so every test uses unique names.
"""

import io
import re
import uuid
from datetime import date, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from openpyxl import load_workbook

from tests.integration.conftest import MakeUser, bearer, login

pytestmark = pytest.mark.integration

API = "/api/v1"


def unique(prefix: str = "Test") -> str:
    return f"{prefix}{uuid.uuid4().hex[:8]}".capitalize()


def unique_phone() -> str:
    return "07" + str(uuid.uuid4().int)[:8]


async def as_user(
    client: AsyncClient, make_user: MakeUser, *roles: Any, mfa: bool = False
) -> dict[str, str]:
    return bearer(await login(client, await make_user(*roles, mfa=mfa)))


async def new_member(client: AsyncClient, clerk: dict[str, str], **fields: Any) -> dict[str, Any]:
    body = {"first_name": unique("Anna"), "last_name": unique("Mollel"), "gender": "F", **fields}
    response = await client.post(f"{API}/members", json=body, headers=clerk)
    assert response.status_code == 201, response.text
    return dict(response.json())


# --- Church profile and departments ----------------------------------------------------


async def test_church_profile_read_by_anyone_changed_by_admin_only(
    client: AsyncClient, make_user: MakeUser
) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    admin = await as_user(client, make_user, "ADMIN", mfa=True)
    profile = (await client.get(f"{API}/church-profile", headers=clerk)).json()
    assert profile["currency_code"] == "TZS"

    body = {k: profile[k] for k in profile if k not in {"currency_code", "updated_at"}}
    assert (await client.put(f"{API}/church-profile", json=body, headers=clerk)).status_code == 403

    changed = {**body, "phone": "0712 000 111", "member_no_prefix": "TST"}
    response = await client.put(f"{API}/church-profile", json=changed, headers=admin)
    try:
        assert response.status_code == 200, response.text
        assert response.json()["phone"] == "+255712000111"
        member = await new_member(client, clerk)
        assert member["member_no"].startswith("TST-")
    finally:
        restored = await client.put(f"{API}/church-profile", json=body, headers=admin)
        assert restored.status_code == 200


async def test_departments_are_maintained_by_admin(
    client: AsyncClient, make_user: MakeUser
) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    admin = await as_user(client, make_user, "ADMIN", mfa=True)
    listed = (await client.get(f"{API}/departments", headers=clerk)).json()
    assert any(d["code"] == "KWAYA" for d in listed)

    code = f"T_{uuid.uuid4().hex[:8].upper()}"
    body = {"code": code, "name_sw": "Idara ya Majaribio", "name_en": "Test Department"}
    assert (await client.post(f"{API}/departments", json=body, headers=clerk)).status_code == 403
    created = await client.post(f"{API}/departments", json=body, headers=admin)
    assert created.status_code == 201
    again = await client.post(f"{API}/departments", json=body, headers=admin)
    assert again.json()["code"] == "DEPARTMENT_CODE_TAKEN"

    dept_id = created.json()["id"]
    off = await client.patch(
        f"{API}/departments/{dept_id}", json={"is_active": False}, headers=admin
    )
    assert off.json()["is_active"] is False
    active_codes = {
        d["code"] for d in (await client.get(f"{API}/departments", headers=clerk)).json()
    }
    assert code not in active_codes


# --- Members ---------------------------------------------------------------------------


async def test_register_a_member(client: AsyncClient, make_user: MakeUser) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    member = await new_member(
        client,
        clerk,
        middle_name="  Neema  ",
        phone="0754 123 456",
        date_of_birth="1990-05-17",
        join_method="BAPTISM",
        baptism_date="2005-08-20",
        email="Anna@Example.ORG",
    )
    assert re.fullmatch(r"[A-Z]{2,6}-\d{5}", member["member_no"])
    assert member["middle_name"] == "Neema"
    assert member["phone"] == "+255754123456"
    assert member["email"] == "anna@example.org"
    assert member["membership_status"] == "ACTIVE"
    assert member["age"] is not None
    assert [h["to_status"] for h in member["status_history"]] == ["ACTIVE"]


async def test_member_numbers_are_unique_and_increasing(
    client: AsyncClient, make_user: MakeUser
) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    first = await new_member(client, clerk)
    second = await new_member(client, clerk)
    number = lambda m: int(m["member_no"].split("-")[1])  # noqa: E731
    assert number(second) == number(first) + 1


@pytest.mark.parametrize(
    ("fields", "code"),
    [
        (
            {"date_of_birth": (date.today() + timedelta(days=2)).isoformat()},
            "DATE_OF_BIRTH_IN_FUTURE",
        ),
        (
            {"date_of_birth": "2000-01-01", "baptism_date": "1999-12-31"},
            "BAPTISM_DATE_BEFORE_BIRTH",
        ),
        ({"household_role": "HEAD"}, "HOUSEHOLD_ROLE_WITHOUT_HOUSEHOLD"),
        ({"household_id": 999_999_999}, "HOUSEHOLD_NOT_FOUND"),
    ],
)
async def test_registration_rules(
    client: AsyncClient, make_user: MakeUser, fields: dict[str, Any], code: str
) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    body = {"first_name": "Rule", "last_name": unique(), "gender": "M", **fields}
    response = await client.post(f"{API}/members", json=body, headers=clerk)
    assert response.status_code == 422, response.text
    assert response.json()["code"] == code


async def test_registration_input_validation(client: AsyncClient, make_user: MakeUser) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    for body in (
        {"first_name": "   ", "last_name": "X", "gender": "F"},
        {"first_name": "A", "last_name": "B", "gender": "F", "phone": "call me"},
        {"first_name": "A", "last_name": "B", "gender": "F", "membership_status": "DECEASED"},
    ):
        response = await client.post(f"{API}/members", json=body, headers=clerk)
        assert response.status_code == 400, body
        assert response.json()["code"] == "VALIDATION_ERROR"


async def test_only_the_clerk_registers_members(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await as_user(client, make_user, "TREASURER", mfa=True)
    body = {"first_name": "No", "last_name": unique(), "gender": "M"}
    assert (await client.post(f"{API}/members", json=body, headers=treasurer)).status_code == 403


async def test_department_limited_readers_are_refused(
    client: AsyncClient, make_user: MakeUser
) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    member = await new_member(client, clerk)
    departments = (await client.get(f"{API}/departments", headers=clerk)).json()
    leader = await as_user(client, make_user, ("DEPT_LEADER", departments[0]["id"]))
    assert (await client.get(f"{API}/members", headers=leader)).status_code == 403
    assert (await client.get(f"{API}/members/{member['id']}", headers=leader)).status_code == 403
    auditor = await as_user(client, make_user, "AUDITOR")
    assert (await client.get(f"{API}/members/{member['id']}", headers=auditor)).status_code == 200


async def test_search_and_filters(client: AsyncClient, make_user: MakeUser) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    surname = unique("Kimaro")
    phone = unique_phone()
    young = await new_member(client, clerk, last_name=surname, date_of_birth="2018-03-01")
    adult = await new_member(
        client, clerk, last_name=surname, gender="M", phone=phone, date_of_birth="1980-03-01"
    )

    def ids(response: Any) -> list[int]:
        return [m["id"] for m in response.json()["items"]]

    by_name = await client.get(f"{API}/members", params={"q": surname.lower()}, headers=clerk)
    assert sorted(ids(by_name)) == sorted([young["id"], adult["id"]])
    by_phone = await client.get(f"{API}/members", params={"q": phone}, headers=clerk)
    assert ids(by_phone) == [adult["id"]]
    spaced = f"{phone[:4]} {phone[4:7]} {phone[7:]}"
    by_spaced_phone = await client.get(f"{API}/members", params={"q": spaced}, headers=clerk)
    assert ids(by_spaced_phone) == [adult["id"]]
    by_part_of_phone = await client.get(f"{API}/members", params={"q": phone[2:9]}, headers=clerk)
    assert ids(by_part_of_phone) == [adult["id"]]
    by_number = await client.get(f"{API}/members", params={"q": adult["member_no"]}, headers=clerk)
    assert ids(by_number) == [adult["id"]]
    children = await client.get(
        f"{API}/members", params={"q": surname, "age_band": "0-12"}, headers=clerk
    )
    assert ids(children) == [young["id"]]
    men = await client.get(f"{API}/members", params={"q": surname, "gender": "M"}, headers=clerk)
    assert ids(men) == [adult["id"]]
    wildcard = await client.get(f"{API}/members", params={"q": "%"}, headers=clerk)
    assert wildcard.json()["total"] == 0


async def test_duplicate_warning(client: AsyncClient, make_user: MakeUser) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    phone = unique_phone()
    existing = await new_member(client, clerk, date_of_birth="1985-01-02", phone=phone)
    same = await client.get(
        f"{API}/members/duplicates",
        params={
            "first_name": existing["first_name"].upper(),
            "last_name": existing["last_name"],
            "date_of_birth": "1985-01-02",
        },
        headers=clerk,
    )
    assert [(d["reason"], d["member"]["id"]) for d in same.json()] == [
        ("NAME_AND_BIRTH_DATE", existing["id"])
    ]
    by_phone = await client.get(
        f"{API}/members/duplicates", params={"phone": "+255" + phone[1:]}, headers=clerk
    )
    assert [d["reason"] for d in by_phone.json()] == ["PHONE"]
    itself = await client.get(
        f"{API}/members/duplicates",
        params={"phone": phone, "exclude_id": existing["id"]},
        headers=clerk,
    )
    assert itself.json() == []


async def test_edits_are_kept_in_history(client: AsyncClient, make_user: MakeUser) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    member = await new_member(client, clerk, occupation="Mwalimu")
    response = await client.patch(
        f"{API}/members/{member['id']}",
        json={"occupation": "Mkulima", "residence": "Mikongeni", "first_name": None},
        headers=clerk,
    )
    assert response.status_code == 200, response.text
    assert response.json()["first_name"] == member["first_name"]  # required: not cleared

    history = (await client.get(f"{API}/members/{member['id']}/history", headers=clerk)).json()
    assert [h["action"] for h in history] == ["UPDATE", "CREATE"]
    changes = {c["field"]: (c["before"], c["after"]) for c in history[0]["changes"]}
    assert changes == {"occupation": ("Mwalimu", "Mkulima"), "residence": (None, "Mikongeni")}
    assert history[0]["user_name"]

    # A household change shows the household's name, not only its id (G23).
    name = unique("Familia")
    household = (await client.post(f"{API}/households", json={"name": name}, headers=clerk)).json()
    moved = await client.patch(
        f"{API}/members/{member['id']}", json={"household_id": household["id"]}, headers=clerk
    )
    assert moved.status_code == 200, moved.text
    history = (await client.get(f"{API}/members/{member['id']}/history", headers=clerk)).json()
    [change] = history[0]["changes"]
    assert change["field"] == "household_id"
    assert (change["before"], change["after"]) == (None, household["id"])
    assert (change["before_label"], change["after_label"]) == (None, name)


async def test_status_changes(client: AsyncClient, make_user: MakeUser) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    treasurer = await as_user(client, make_user, "TREASURER", mfa=True)
    member = await new_member(client, clerk)
    body = {
        "status": "INACTIVE",
        "effective_date": date.today().isoformat(),
        "reason": "Hajahudhuria kwa mwaka mmoja",
        "board_minute_ref": "BK/2026/14",
    }
    url = f"{API}/members/{member['id']}/status"
    assert (await client.post(url, json=body, headers=treasurer)).status_code == 403
    changed = await client.post(url, json=body, headers=clerk)
    assert changed.status_code == 200, changed.text
    detail = changed.json()
    assert detail["membership_status"] == "INACTIVE"
    latest = detail["status_history"][0]
    assert (latest["from_status"], latest["to_status"], latest["board_minute_ref"]) == (
        "ACTIVE",
        "INACTIVE",
        "BK/2026/14",
    )
    again = await client.post(url, json=body, headers=clerk)
    assert again.json()["code"] == "STATUS_UNCHANGED"
    no_reason = await client.post(
        url, json={**body, "status": "ACTIVE", "reason": ""}, headers=clerk
    )
    assert no_reason.status_code == 400


async def test_members_are_never_deleted(client: AsyncClient, make_user: MakeUser) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    member = await new_member(client, clerk)
    response = await client.delete(f"{API}/members/{member['id']}", headers=clerk)
    assert response.status_code == 405


async def test_export_is_an_audited_excel_file(client: AsyncClient, make_user: MakeUser) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    surname = unique("Export")
    await new_member(client, clerk, last_name=surname)
    response = await client.get(f"{API}/members/export", params={"q": surname}, headers=clerk)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/vnd.openxmlformats")
    rows = list(load_workbook(io.BytesIO(response.content)).active.values)  # type: ignore[union-attr]
    assert rows[0][0] == "Namba"
    assert [r[3] for r in rows[1:]] == [surname]

    admin = await as_user(client, make_user, "ADMIN", mfa=True)
    logs = await client.get(
        f"{API}/audit-logs", params={"action": "EXPORT", "entity_type": "member"}, headers=admin
    )
    assert any(e["after_data"]["filters"]["q"] == surname for e in logs.json()["items"])


async def test_statistics(client: AsyncClient, make_user: MakeUser) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    await new_member(client, clerk, date_of_birth="2001-06-01", join_date="2020-01-04")
    stats = (await client.get(f"{API}/members/stats", headers=clerk)).json()
    assert stats["total"] >= 1
    assert set(stats["by_status"]) >= {"ACTIVE", "DECEASED", "NON_MEMBER"}
    assert set(stats["active_by_age_band"]) == {"0-12", "13-18", "19-35", "36-59", "60+", "UNKNOWN"}
    assert stats["active_by_join_year"]["2020"] >= 1


# --- Households and /me ----------------------------------------------------------------


async def test_households(client: AsyncClient, make_user: MakeUser) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    name = f"Familia ya {unique()}"
    created = await client.post(f"{API}/households", json={"name": name}, headers=clerk)
    assert created.status_code == 201
    household_id = created.json()["id"]
    member = await new_member(client, clerk, household_id=household_id, household_role="HEAD")
    assert member["household"] == {"id": household_id, "name": name}

    detail = (await client.get(f"{API}/households/{household_id}", headers=clerk)).json()
    assert [m["id"] for m in detail["members"]] == [member["id"]]
    listed = (await client.get(f"{API}/households", params={"q": name}, headers=clerk)).json()
    assert [(h["id"], h["member_count"]) for h in listed["items"]] == [(household_id, 1)]
    filtered = await client.get(
        f"{API}/members", params={"household_id": household_id}, headers=clerk
    )
    assert [m["id"] for m in filtered.json()["items"]] == [member["id"]]


async def test_users_set_their_own_language(client: AsyncClient, make_user: MakeUser) -> None:
    clerk = await as_user(client, make_user, "CLERK")
    response = await client.patch(
        f"{API}/me", json={"preferred_language": "en", "phone": "0712 999 888"}, headers=clerk
    )
    assert response.status_code == 200
    assert (response.json()["preferred_language"], response.json()["phone"]) == (
        "en",
        "+255712999888",
    )
