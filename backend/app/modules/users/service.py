"""User administration (users.manage), BR-ADM-01 and Security §3-4."""

import secrets
from typing import Any

from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.audit import RequestContext
from app.core.errors import ApiError, business_rule, conflict, not_found
from app.core.security import hash_password, password_problems
from app.modules.auth.models import MfaRecoveryCode
from app.modules.auth.service import end_all_sessions
from app.modules.departments.models import Department
from app.modules.members.models import Member
from app.modules.users.models import User, UserRole
from app.modules.users.repository import (
    Principal,
    RoleGrant,
    get_user,
    normalize_username,
    roles_by_code,
    user_role_grants,
)
from app.modules.users.schemas import RoleGrantIn, UserCreate, UserUpdate

# Roles that may be limited to a department (Security §4.1).
SCOPED_ROLES = frozenset({"DEPT_LEADER", "ELDER"})
# A department leader always leads one department; an elder may serve the whole church.
REQUIRES_DEPARTMENT = frozenset({"DEPT_LEADER"})


def generate_temporary_password() -> str:
    # 4 groups of 4 from an unambiguous alphabet: easy to read out, ~80 bits.
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    groups = ("".join(secrets.choice(alphabet) for _ in range(4)) for _ in range(4))
    return "-".join(groups)


def _snapshot(user: User) -> dict[str, Any]:
    return {
        "username": user.username,
        "full_name": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "member_id": user.member_id,
        "preferred_language": str(user.preferred_language),
        "is_active": user.is_active,
    }


async def _require_user(session: AsyncSession, user_id: int) -> User:
    user = await get_user(session, user_id)
    if user is None:
        raise not_found("USER_NOT_FOUND", "User not found")
    return user


async def _check_member(session: AsyncSession, member_id: int | None) -> None:
    if member_id is not None and await session.get(Member, member_id) is None:
        raise business_rule("MEMBER_NOT_FOUND", "Linked member does not exist")


async def _apply_roles(
    session: AsyncSession, actor: Principal, user: User, grants: list[RoleGrantIn]
) -> list[RoleGrant]:
    wanted = {RoleGrant(g.role_code.upper(), g.department_id) for g in grants}
    roles = await roles_by_code(session, {g.role_code for g in wanted})
    for grant in wanted:
        if grant.role_code not in roles:
            raise business_rule("ROLE_NOT_FOUND", f"Unknown role {grant.role_code}")
        if grant.role_code in REQUIRES_DEPARTMENT and grant.department_id is None:
            # Without a department the grant would cover the whole church.
            raise business_rule(
                "DEPARTMENT_REQUIRED", f"{grant.role_code} needs the department it leads"
            )
        if grant.department_id is not None:
            if grant.role_code not in SCOPED_ROLES:
                raise business_rule(
                    "ROLE_NOT_SCOPABLE", f"{grant.role_code} cannot be limited to a department"
                )
            if await session.get(Department, grant.department_id) is None:
                raise business_rule("DEPARTMENT_NOT_FOUND", "Department does not exist")
    if user.id == actor.user_id and not any(g.role_code == "ADMIN" for g in wanted):
        # Prevents an administrator locking everyone out by mistake.
        raise business_rule("CANNOT_REMOVE_OWN_ADMIN", "You cannot remove your own ADMIN role")

    await session.execute(delete(UserRole).where(UserRole.user_id == user.id))
    await session.flush()
    session.add_all(
        UserRole(
            user_id=user.id,
            role_id=roles[g.role_code].id,
            department_id=g.department_id,
            granted_by=actor.user_id,
        )
        for g in wanted
    )
    return sorted(wanted, key=lambda g: (g.role_code, g.department_id or 0))


async def create_user(
    session: AsyncSession, ctx: RequestContext, actor: Principal, data: UserCreate
) -> tuple[User, list[RoleGrant], str]:
    username = normalize_username(data.username)
    password = data.temporary_password or generate_temporary_password()
    if data.temporary_password:
        problems = password_problems(password, username)
        if problems:
            raise business_rule(problems[0], "Temporary password does not meet the policy")
    await _check_member(session, data.member_id)

    user = User(
        username=username,
        full_name=data.full_name.strip(),
        email=str(data.email).lower() if data.email else None,
        phone=data.phone,
        member_id=data.member_id,
        preferred_language=data.preferred_language,
        password_hash=hash_password(password),
        must_change_password=True,
    )
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise conflict("USERNAME_OR_EMAIL_TAKEN", "Username or email already in use") from exc

    grants = await _apply_roles(session, actor, user, data.roles)
    audit.record(
        session,
        ctx,
        action="CREATE",
        entity_type="user",
        entity_id=user.id,
        user_id=actor.user_id,
        after={**_snapshot(user), "roles": [g.__dict__ for g in grants]},
    )
    await session.commit()
    await session.refresh(user)
    return user, grants, password


async def update_user(
    session: AsyncSession, ctx: RequestContext, actor: Principal, user_id: int, data: UserUpdate
) -> User:
    user = await _require_user(session, user_id)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("is_active") is False and user.id == actor.user_id:
        raise business_rule("CANNOT_DEACTIVATE_SELF", "You cannot deactivate your own account")
    if "member_id" in changes:
        await _check_member(session, changes["member_id"])
    if "email" in changes and changes["email"] is not None:
        changes["email"] = str(changes["email"]).lower()

    before = _snapshot(user)
    for field, value in changes.items():
        setattr(user, field, value)
    if changes.get("is_active") is False:
        await end_all_sessions(session, user)  # leavers are deactivated, never deleted
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise conflict("USERNAME_OR_EMAIL_TAKEN", "Username or email already in use") from exc
    audit.record(
        session,
        ctx,
        action="UPDATE",
        entity_type="user",
        entity_id=user.id,
        user_id=actor.user_id,
        before=before,
        after=_snapshot(user),
    )
    await session.commit()
    await session.refresh(user)
    return user


async def set_roles(
    session: AsyncSession,
    ctx: RequestContext,
    actor: Principal,
    user_id: int,
    grants: list[RoleGrantIn],
) -> tuple[User, list[RoleGrant]]:
    user = await _require_user(session, user_id)
    before = await user_role_grants(session, user.id)
    after = await _apply_roles(session, actor, user, grants)
    # New rights apply at the next token; removed rights must not linger in old tokens.
    await end_all_sessions(session, user)
    audit.record(
        session,
        ctx,
        action="ROLE_CHANGE",
        entity_type="user",
        entity_id=user.id,
        user_id=actor.user_id,
        before={"roles": [g.__dict__ for g in before]},
        after={"roles": [g.__dict__ for g in after]},
    )
    await session.commit()
    await session.refresh(user)
    return user, after


async def reset_password(
    session: AsyncSession, ctx: RequestContext, actor: Principal, user_id: int
) -> tuple[User, str]:
    user = await _require_user(session, user_id)
    if user.id == actor.user_id:
        raise business_rule("USE_PASSWORD_CHANGE", "Use password change for your own account")
    password = generate_temporary_password()
    user.password_hash = hash_password(password)
    user.must_change_password = True
    user.failed_login_count = 0
    user.locked_until = None
    await end_all_sessions(session, user)
    audit.record(
        session,
        ctx,
        action="PASSWORD_RESET",
        entity_type="user",
        entity_id=user.id,
        user_id=actor.user_id,
    )
    await session.commit()
    await session.refresh(user)
    return user, password


async def unlock(
    session: AsyncSession, ctx: RequestContext, actor: Principal, user_id: int
) -> User:
    user = await _require_user(session, user_id)
    user.failed_login_count = 0
    user.locked_until = None
    audit.record(
        session,
        ctx,
        action="UNLOCK",
        entity_type="user",
        entity_id=user.id,
        user_id=actor.user_id,
    )
    await session.commit()
    await session.refresh(user)
    return user


async def force_logout(
    session: AsyncSession, ctx: RequestContext, actor: Principal, user_id: int
) -> User:
    user = await _require_user(session, user_id)
    await end_all_sessions(session, user)
    audit.record(
        session,
        ctx,
        action="FORCE_LOGOUT",
        entity_type="user",
        entity_id=user.id,
        user_id=actor.user_id,
    )
    await session.commit()
    await session.refresh(user)
    return user


async def reset_mfa(
    session: AsyncSession, ctx: RequestContext, actor: Principal, user_id: int
) -> User:
    """For a lost phone: the user enrols again at next login (if their role needs MFA)."""
    user = await _require_user(session, user_id)
    if user.id == actor.user_id:
        raise ApiError(422, "CANNOT_RESET_OWN_MFA", "Ask another administrator to reset it")
    user.mfa_enabled = False
    user.mfa_secret_enc = None
    await session.execute(delete(MfaRecoveryCode).where(MfaRecoveryCode.user_id == user.id))
    await end_all_sessions(session, user)
    audit.record(
        session,
        ctx,
        action="MFA_RESET",
        entity_type="user",
        entity_id=user.id,
        user_id=actor.user_id,
    )
    await session.commit()
    await session.refresh(user)
    return user
