"""/me, /users, /roles, /permissions (System Design §2.4)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core import audit
from app.core.errors import not_found
from app.modules.auth.dependencies import ContextDep, PrincipalDep, SelfDep, SessionDep, require
from app.modules.users import repository, service
from app.modules.users.models import User
from app.modules.users.repository import Principal, RoleGrant
from app.modules.users.schemas import (
    MeOut,
    MeUpdate,
    PermissionOut,
    RoleGrantOut,
    RoleOut,
    RolesUpdate,
    TemporaryPasswordOut,
    UserCreate,
    UserDetailOut,
    UserOut,
    UserPage,
    UserUpdate,
)

router = APIRouter(tags=["users"])

ManageUsers = Annotated[Principal, Depends(require("users.manage"))]


def _detail(user: User, grants: list[RoleGrant], member_name: str | None = None) -> UserDetailOut:
    return UserDetailOut(
        **UserOut.model_validate(user).model_dump(),
        roles=[RoleGrantOut(role_code=g.role_code, department_id=g.department_id) for g in grants],
        member_name=member_name,
    )


def _me(principal: Principal) -> MeOut:
    permissions: dict[str, list[int] | None] = {}
    for code in sorted(principal.permissions):
        scope = principal.department_scope(code)
        permissions[code] = None if scope is None else sorted(scope)
    return MeOut(
        **_detail(principal.user, principal.roles).model_dump(),
        permissions=permissions,
        requires_mfa=principal.requires_mfa,
    )


@router.get("/me")
async def me(self_: SelfDep) -> MeOut:
    """Works with limited tokens too, so the UI can show the password / MFA screens."""
    principal, _ = self_
    return _me(principal)


@router.patch("/me")
async def update_me(
    body: MeUpdate, session: SessionDep, ctx: ContextDep, principal: PrincipalDep
) -> MeOut:
    """The signed-in user's own language and phone. Everything else is set by an admin."""
    user = principal.user
    changes = body.model_dump(exclude_unset=True)
    if changes.get("preferred_language") is None:
        changes.pop("preferred_language", None)  # cannot be cleared
    before = {k: str(getattr(user, k)) if getattr(user, k) else None for k in changes}
    for field, value in changes.items():
        setattr(user, field, value)
    after = {k: str(getattr(user, k)) if getattr(user, k) else None for k in changes}
    if after != before:
        audit.record(
            session,
            ctx,
            action="UPDATE",
            entity_type="user",
            entity_id=user.id,
            user_id=user.id,
            before=before,
            after=after,
        )
    await session.commit()
    await session.refresh(user)
    return _me(principal)


@router.get("/users")
async def list_users(
    session: SessionDep,
    _: ManageUsers,
    q: Annotated[str | None, Query(max_length=60)] = None,
    member_id: Annotated[int | None, Query(description="Accounts linked to this member")] = None,
    role: Annotated[str | None, Query(max_length=40, description="Holding this role")] = None,
    active: Annotated[bool | None, Query(description="Only active, or only inactive")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> UserPage:
    """Users with their roles and linked member, by name (most recent first not needed:
    the church has a few dozen accounts)."""
    users, total = await repository.list_users(
        session,
        q=q,
        member_id=member_id,
        role=role,
        active=active,
        page=page,
        page_size=page_size,
    )
    grants = await repository.grants_by_user(session, [u.id for u in users])
    names = await repository.member_names(session, {u.member_id for u in users if u.member_id})
    return UserPage(
        items=[_detail(u, grants[u.id], names.get(u.member_id or 0)) for u in users],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/users", status_code=201)
async def create_user(
    body: UserCreate, session: SessionDep, ctx: ContextDep, actor: ManageUsers
) -> TemporaryPasswordOut:
    user, grants, password = await service.create_user(session, ctx, actor, body)
    return TemporaryPasswordOut(user=_detail(user, grants), temporary_password=password)


@router.get("/users/{user_id}")
async def get_user(user_id: int, session: SessionDep, _: ManageUsers) -> UserDetailOut:
    user = await repository.get_user(session, user_id)
    if user is None:
        raise not_found("USER_NOT_FOUND", "User not found")
    names = await repository.member_names(session, {user.member_id} if user.member_id else set())
    return _detail(
        user, await repository.user_role_grants(session, user.id), names.get(user.member_id or 0)
    )


@router.patch("/users/{user_id}")
async def update_user(
    user_id: int, body: UserUpdate, session: SessionDep, ctx: ContextDep, actor: ManageUsers
) -> UserDetailOut:
    user = await service.update_user(session, ctx, actor, user_id, body)
    return _detail(user, await repository.user_role_grants(session, user.id))


@router.put("/users/{user_id}/roles")
async def set_roles(
    user_id: int, body: RolesUpdate, session: SessionDep, ctx: ContextDep, actor: ManageUsers
) -> UserDetailOut:
    user, grants = await service.set_roles(session, ctx, actor, user_id, body.roles)
    return _detail(user, grants)


@router.post("/users/{user_id}/reset-password")
async def reset_password(
    user_id: int, session: SessionDep, ctx: ContextDep, actor: ManageUsers
) -> TemporaryPasswordOut:
    user, password = await service.reset_password(session, ctx, actor, user_id)
    grants = await repository.user_role_grants(session, user.id)
    return TemporaryPasswordOut(user=_detail(user, grants), temporary_password=password)


@router.post("/users/{user_id}/unlock")
async def unlock(
    user_id: int, session: SessionDep, ctx: ContextDep, actor: ManageUsers
) -> UserDetailOut:
    user = await service.unlock(session, ctx, actor, user_id)
    return _detail(user, await repository.user_role_grants(session, user.id))


@router.post("/users/{user_id}/force-logout")
async def force_logout(
    user_id: int, session: SessionDep, ctx: ContextDep, actor: ManageUsers
) -> UserDetailOut:
    user = await service.force_logout(session, ctx, actor, user_id)
    return _detail(user, await repository.user_role_grants(session, user.id))


@router.post("/users/{user_id}/reset-mfa")
async def reset_mfa(
    user_id: int, session: SessionDep, ctx: ContextDep, actor: ManageUsers
) -> UserDetailOut:
    user = await service.reset_mfa(session, ctx, actor, user_id)
    return _detail(user, await repository.user_role_grants(session, user.id))


@router.get("/roles")
async def list_roles(session: SessionDep, _: ManageUsers) -> list[RoleOut]:
    return [
        RoleOut(code=r.code, name=r.name, description=r.description, permissions=perms)
        for r, perms in await repository.list_roles_with_permissions(session)
    ]


@router.get("/permissions")
async def list_permissions(session: SessionDep, _: ManageUsers) -> list[PermissionOut]:
    return [PermissionOut.model_validate(p) for p in await repository.list_permissions(session)]
