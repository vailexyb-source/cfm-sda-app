"""End-to-end auth and user administration through the HTTP API (Security §3-4)."""

import pyotp
import pytest
from httpx import AsyncClient

from tests.integration.conftest import PASSWORD, MakeUser, bearer, login

pytestmark = pytest.mark.integration

API = "/api/v1"
REFRESH_HEADERS = {"X-Requested-With": "fetch"}


# --- Login -----------------------------------------------------------------------------


async def test_login_returns_access_token_and_strict_refresh_cookie(
    client: AsyncClient, make_user: MakeUser
) -> None:
    user = await make_user("CLERK")
    response = await client.post(
        f"{API}/auth/login", json={"username": user.username.upper(), "password": PASSWORD}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["purpose"] == "access"
    assert body["expires_in"] == 15 * 60
    cookie = response.headers["set-cookie"].lower()
    assert "cfm_refresh=" in cookie
    assert "httponly" in cookie
    assert "samesite=strict" in cookie
    assert "path=/api/v1/auth" in cookie
    assert response.headers["cache-control"] == "no-store"


async def test_wrong_password_and_unknown_user_look_the_same(
    client: AsyncClient, make_user: MakeUser
) -> None:
    user = await make_user("CLERK")
    wrong = await client.post(
        f"{API}/auth/login", json={"username": user.username, "password": "not the password"}
    )
    unknown = await client.post(
        f"{API}/auth/login", json={"username": "nobody_here", "password": "not the password"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert wrong.headers["content-type"].startswith("application/problem+json")


async def test_five_failures_lock_the_account_until_an_admin_unlocks_it(
    client: AsyncClient, make_user: MakeUser
) -> None:
    user = await make_user("CLERK")
    for _ in range(5):
        await client.post(
            f"{API}/auth/login", json={"username": user.username, "password": "wrong password"}
        )
    locked = await client.post(
        f"{API}/auth/login", json={"username": user.username, "password": PASSWORD}
    )
    assert locked.status_code == 401  # right password, but locked

    admin = await make_user("ADMIN", mfa=True)
    admin_token = await login(client, admin)
    unlocked = await client.post(f"{API}/users/{user.id}/unlock", headers=bearer(admin_token))
    assert unlocked.status_code == 200
    assert await login(client, user)


async def test_validation_errors_are_problem_json_400(client: AsyncClient) -> None:
    response = await client.post(f"{API}/auth/login", json={"username": ""})
    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION_ERROR"


# --- Tokens ----------------------------------------------------------------------------


async def test_endpoints_need_a_valid_token(client: AsyncClient) -> None:
    assert (await client.get(f"{API}/me")).status_code == 401
    assert (await client.get(f"{API}/me", headers=bearer("not.a.jwt"))).status_code == 401


async def test_refresh_needs_the_csrf_header(client: AsyncClient, make_user: MakeUser) -> None:
    await login(client, await make_user("CLERK"))
    assert (await client.post(f"{API}/auth/refresh")).status_code == 400


async def test_refresh_rotates_and_reuse_ends_the_whole_session(
    client: AsyncClient, make_user: MakeUser
) -> None:
    await login(client, await make_user("CLERK"))
    first_cookie = client.cookies["cfm_refresh"]

    rotated = await client.post(f"{API}/auth/refresh", headers=REFRESH_HEADERS)
    assert rotated.status_code == 200
    second_cookie = client.cookies["cfm_refresh"]
    assert second_cookie != first_cookie

    # Replaying the old cookie is treated as theft...
    client.cookies.set("cfm_refresh", first_cookie, path="/api/v1/auth")
    replay = await client.post(f"{API}/auth/refresh", headers=REFRESH_HEADERS)
    assert replay.status_code == 401
    # ...so the newest token of that session is revoked too.
    client.cookies.set("cfm_refresh", second_cookie, path="/api/v1/auth")
    after = await client.post(f"{API}/auth/refresh", headers=REFRESH_HEADERS)
    assert after.status_code == 401


async def test_logout_revokes_the_refresh_token(client: AsyncClient, make_user: MakeUser) -> None:
    await login(client, await make_user("CLERK"))
    cookie = client.cookies["cfm_refresh"]
    assert (await client.post(f"{API}/auth/logout")).status_code == 204
    client.cookies.set("cfm_refresh", cookie, path="/api/v1/auth")
    assert (await client.post(f"{API}/auth/refresh", headers=REFRESH_HEADERS)).status_code == 401


# --- Forced password change ------------------------------------------------------------


async def test_first_login_token_only_allows_changing_the_password(
    client: AsyncClient, make_user: MakeUser
) -> None:
    user = await make_user("CLERK", must_change_password=True)
    response = await client.post(
        f"{API}/auth/login", json={"username": user.username, "password": PASSWORD}
    )
    limited = response.json()["access_token"]
    assert response.json()["purpose"] == "password_change"

    assert (await client.get(f"{API}/me", headers=bearer(limited))).status_code == 200
    blocked = await client.get(f"{API}/audit-logs", headers=bearer(limited))
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "PASSWORD_CHANGE_REQUIRED"

    weak = await client.post(
        f"{API}/auth/password/change",
        json={"current_password": PASSWORD, "new_password": "password123"},
        headers=bearer(limited),
    )
    assert weak.status_code == 422

    changed = await client.post(
        f"{API}/auth/password/change",
        json={"current_password": PASSWORD, "new_password": "jua linawaka sana leo"},
        headers=bearer(limited),
    )
    assert changed.status_code == 200
    assert changed.json()["purpose"] == "access"
    # The old token died with the password change.
    assert (await client.get(f"{API}/me", headers=bearer(limited))).status_code == 401


# --- MFA -------------------------------------------------------------------------------


async def test_treasurer_must_enrol_mfa_then_needs_a_code(
    client: AsyncClient, make_user: MakeUser
) -> None:
    user = await make_user("TREASURER")
    first = await client.post(
        f"{API}/auth/login", json={"username": user.username, "password": PASSWORD}
    )
    assert first.json()["purpose"] == "mfa_setup"
    limited = first.json()["access_token"]

    setup = await client.post(f"{API}/auth/mfa/setup", headers=bearer(limited))
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    assert setup.json()["otpauth_uri"].startswith("otpauth://totp/")

    bad = await client.post(
        f"{API}/auth/mfa/verify", json={"otp": "000000"}, headers=bearer(limited)
    )
    assert bad.status_code == 422
    verified = await client.post(
        f"{API}/auth/mfa/verify", json={"otp": pyotp.TOTP(secret).now()}, headers=bearer(limited)
    )
    assert verified.status_code == 200
    assert verified.json()["purpose"] == "access"
    codes = verified.json()["recovery_codes"]
    assert len(codes) == 10 and len(set(codes)) == 10

    no_code = await client.post(
        f"{API}/auth/login", json={"username": user.username, "password": PASSWORD}
    )
    assert no_code.status_code == 401
    assert no_code.json()["code"] == "MFA_REQUIRED"

    with_code = await client.post(
        f"{API}/auth/login",
        json={"username": user.username, "password": PASSWORD, "otp": pyotp.TOTP(secret).now()},
    )
    assert with_code.status_code == 200

    # A recovery code works exactly once.
    recovery = {"username": user.username, "password": PASSWORD, "otp": codes[0].lower()}
    assert (await client.post(f"{API}/auth/login", json=recovery)).status_code == 200
    assert (await client.post(f"{API}/auth/login", json=recovery)).status_code == 401


# --- Permissions -----------------------------------------------------------------------


async def test_user_admin_needs_users_manage(client: AsyncClient, make_user: MakeUser) -> None:
    treasurer = await make_user("TREASURER", mfa=True)
    token = await login(client, treasurer)
    response = await client.get(f"{API}/users", headers=bearer(token))
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"


async def test_me_lists_permissions_with_department_scope(
    client: AsyncClient, make_user: MakeUser
) -> None:
    leader = await make_user(("DEPT_LEADER", 6))  # 6 = KWAYA in the seed data
    me = (await client.get(f"{API}/me", headers=bearer(await login(client, leader)))).json()
    assert me["permissions"]["requests.create"] == [6]
    assert me["permissions"]["members.read"] == [6]
    assert "receipts.post" not in me["permissions"]
    assert me["requires_mfa"] is False


async def test_admin_has_no_money_permissions(client: AsyncClient, make_user: MakeUser) -> None:
    admin = await make_user("ADMIN", mfa=True)
    me = (await client.get(f"{API}/me", headers=bearer(await login(client, admin)))).json()
    assert not [
        p for p in me["permissions"] if p.startswith(("receipts.", "banking.", "vouchers."))
    ]


# --- User administration ---------------------------------------------------------------


async def test_admin_creates_a_user_who_must_change_the_temporary_password(
    client: AsyncClient, make_user: MakeUser
) -> None:
    admin = await make_user("ADMIN", mfa=True)
    token = await login(client, admin)
    username = f"new_{admin.id}"
    created = await client.post(
        f"{API}/users",
        json={
            "username": username,
            "full_name": "Asha Mohamedi",
            "roles": [{"role_code": "DEPT_LEADER", "department_id": 8}],
        },
        headers=bearer(token),
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["user"]["must_change_password"] is True
    assert body["user"]["roles"] == [{"role_code": "DEPT_LEADER", "department_id": 8}]

    first = await client.post(
        f"{API}/auth/login",
        json={"username": username, "password": body["temporary_password"]},
    )
    assert first.json()["purpose"] == "password_change"

    duplicate = await client.post(
        f"{API}/users", json={"username": username, "full_name": "Again"}, headers=bearer(token)
    )
    assert duplicate.status_code == 409


async def test_only_department_roles_can_be_scoped(
    client: AsyncClient, make_user: MakeUser
) -> None:
    admin = await make_user("ADMIN", mfa=True)
    target = await make_user()
    response = await client.put(
        f"{API}/users/{target.id}/roles",
        json={"roles": [{"role_code": "TREASURER", "department_id": 3}]},
        headers=bearer(await login(client, admin)),
    )
    assert response.status_code == 422
    assert response.json()["code"] == "ROLE_NOT_SCOPABLE"


async def test_admin_cannot_remove_own_admin_role(client: AsyncClient, make_user: MakeUser) -> None:
    admin = await make_user("ADMIN", mfa=True)
    response = await client.put(
        f"{API}/users/{admin.id}/roles",
        json={"roles": [{"role_code": "CLERK"}]},
        headers=bearer(await login(client, admin)),
    )
    assert response.status_code == 422
    assert response.json()["code"] == "CANNOT_REMOVE_OWN_ADMIN"


async def test_force_logout_kills_existing_tokens(client: AsyncClient, make_user: MakeUser) -> None:
    admin = await make_user("ADMIN", mfa=True)
    clerk = await make_user("CLERK")
    clerk_token = await login(client, clerk)
    admin_token = await login(client, admin)

    forced = await client.post(f"{API}/users/{clerk.id}/force-logout", headers=bearer(admin_token))
    assert forced.status_code == 200
    assert (await client.get(f"{API}/me", headers=bearer(clerk_token))).status_code == 401


async def test_role_change_takes_effect_on_new_tokens_only(
    client: AsyncClient, make_user: MakeUser
) -> None:
    admin = await make_user("ADMIN", mfa=True)
    clerk = await make_user("CLERK")
    old_token = await login(client, clerk)
    await client.put(
        f"{API}/users/{clerk.id}/roles",
        json={"roles": [{"role_code": "AUDITOR"}]},
        headers=bearer(await login(client, admin)),
    )
    assert (await client.get(f"{API}/me", headers=bearer(old_token))).status_code == 401
    me = (await client.get(f"{API}/me", headers=bearer(await login(client, clerk)))).json()
    assert me["roles"] == [{"role_code": "AUDITOR", "department_id": None}]


async def test_logins_and_admin_actions_are_audited(
    client: AsyncClient, make_user: MakeUser
) -> None:
    admin = await make_user("ADMIN", mfa=True)
    clerk = await make_user("CLERK")
    token = await login(client, admin)
    await client.post(f"{API}/users/{clerk.id}/unlock", headers=bearer(token))

    logs = await client.get(
        f"{API}/audit-logs",
        params={"entity_type": "user", "entity_id": str(clerk.id)},
        headers=bearer(token),
    )
    assert logs.status_code == 200
    actions = [item["action"] for item in logs.json()["items"]]
    assert "UNLOCK" in actions

    own = await client.get(
        f"{API}/audit-logs",
        params={"entity_id": str(admin.id), "action": "login"},
        headers=bearer(token),
    )
    entry = own.json()["items"][0]
    assert entry["ip_address"] and entry["request_id"]
    assert "password" not in str(entry)


async def test_a_department_leader_needs_a_department(
    client: AsyncClient, make_user: MakeUser
) -> None:
    admin = bearer(await login(client, await make_user("ADMIN", mfa=True)))
    target = await make_user()
    url = f"{API}/users/{target.id}/roles"
    whole_church = await client.put(
        url, json={"roles": [{"role_code": "DEPT_LEADER"}]}, headers=admin
    )
    assert (whole_church.status_code, whole_church.json()["code"]) == (422, "DEPARTMENT_REQUIRED")
    # An elder may serve the whole church, or be limited to departments.
    elder = await client.put(
        url,
        json={"roles": [{"role_code": "ELDER"}, {"role_code": "ELDER", "department_id": 6}]},
        headers=admin,
    )
    assert elder.status_code == 200, elder.text


async def test_the_users_list_shows_roles_and_filters(
    client: AsyncClient, make_user: MakeUser
) -> None:
    admin = bearer(await login(client, await make_user("ADMIN", mfa=True)))
    clerk = bearer(await login(client, await make_user("CLERK")))
    member = await client.post(
        f"{API}/members",
        json={"first_name": "Rehema", "middle_name": "Joy", "last_name": "Mfano", "gender": "F"},
        headers=clerk,
    )
    assert member.status_code == 201, member.text
    leader = await make_user(("DEPT_LEADER", 6), member_id=member.json()["id"])
    gone = await make_user("AUDITOR")
    deactivated = await client.patch(
        f"{API}/users/{gone.id}", json={"is_active": False}, headers=admin
    )
    assert deactivated.status_code == 200, deactivated.text

    leaders = await client.get(
        f"{API}/users", params={"role": "dept_leader", "q": leader.username}, headers=admin
    )
    found = next(u for u in leaders.json()["items"] if u["id"] == leader.id)
    assert found["roles"] == [{"role_code": "DEPT_LEADER", "department_id": 6}]
    assert found["member_name"] == "Rehema Joy Mfano"
    assert all(
        any(r["role_code"] == "DEPT_LEADER" for r in u["roles"]) for u in leaders.json()["items"]
    )
    detail = await client.get(f"{API}/users/{leader.id}", headers=admin)
    assert detail.json()["member_name"] == "Rehema Joy Mfano"

    inactive = await client.get(
        f"{API}/users",
        params={"active": "false", "role": "AUDITOR", "q": gone.username},
        headers=admin,
    )
    assert [u["id"] for u in inactive.json()["items"]] == [gone.id]
    active = await client.get(
        f"{API}/users", params={"active": "true", "q": gone.username}, headers=admin
    )
    assert active.json()["items"] == []
