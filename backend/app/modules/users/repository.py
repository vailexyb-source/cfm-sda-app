"""Database access for users, roles and permissions."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.users.models import Permission, Role, RolePermission, User, UserRole

# Security §3: MFA is required for these roles.
MFA_REQUIRED_ROLES = frozenset({"ADMIN", "TREASURER", "ASST_TREASURER", "PASTOR", "HEAD_ELDER"})


@dataclass(frozen=True)
class RoleGrant:
    role_code: str
    department_id: int | None


@dataclass
class Principal:
    """The authenticated user and what they may do.

    permissions maps a permission code to the departments it is limited to; None in the
    set means the permission is held without a department limit (Security §4.1).
    """

    user: User
    roles: list[RoleGrant]
    permissions: dict[str, set[int | None]] = field(default_factory=dict)
    # Which role grants give each permission: for rules that depend on the role, such as
    # an asset custodian reading only the assets in their care.
    granted_by: dict[str, set[RoleGrant]] = field(default_factory=dict)

    @property
    def user_id(self) -> int:
        return self.user.id

    def has(self, permission: str) -> bool:
        return permission in self.permissions

    def department_scope(self, permission: str) -> set[int] | None:
        """None = every department; otherwise only these department ids."""
        scopes = self.permissions.get(permission, set())
        if None in scopes:
            return None
        return {d for d in scopes if d is not None}

    def can_for_department(self, permission: str, department_id: int) -> bool:
        scope = self.department_scope(permission)
        return self.has(permission) and (scope is None or department_id in scope)

    @property
    def requires_mfa(self) -> bool:
        return any(g.role_code in MFA_REQUIRED_ROLES for g in self.roles)


def normalize_username(username: str) -> str:
    return username.strip().lower()


async def get_user(session: AsyncSession, user_id: int) -> User | None:
    return await session.get(User, user_id)


async def get_user_by_username(session: AsyncSession, username: str) -> User | None:
    result = await session.execute(
        select(User).where(User.username == normalize_username(username))
    )
    return result.scalar_one_or_none()


async def load_principal(session: AsyncSession, user: User) -> Principal:
    grants_result = await session.execute(
        select(Role.code, UserRole.department_id, Permission.code)
        .join(UserRole, UserRole.role_id == Role.id)
        .outerjoin(RolePermission, RolePermission.role_id == Role.id)
        .outerjoin(Permission, Permission.id == RolePermission.permission_id)
        .where(UserRole.user_id == user.id)
    )
    roles: dict[RoleGrant, None] = {}
    permissions: dict[str, set[int | None]] = {}
    granted_by: dict[str, set[RoleGrant]] = {}
    for role_code, department_id, permission_code in grants_result:
        roles[RoleGrant(role_code, department_id)] = None
        if permission_code is not None:
            permissions.setdefault(permission_code, set()).add(department_id)
            granted_by.setdefault(permission_code, set()).add(RoleGrant(role_code, department_id))
    return Principal(user=user, roles=list(roles), permissions=permissions, granted_by=granted_by)


async def list_users(
    session: AsyncSession,
    *,
    q: str | None,
    page: int,
    page_size: int,
    member_id: int | None = None,
    role: str | None = None,
    active: bool | None = None,
) -> tuple[Sequence[User], int]:
    query = select(User)
    if member_id is not None:
        query = query.where(User.member_id == member_id)
    if active is not None:
        query = query.where(User.is_active.is_(active))
    if role:
        query = query.where(
            User.id.in_(
                select(UserRole.user_id)
                .join(Role, Role.id == UserRole.role_id)
                .where(Role.code == role.upper())
            )
        )
    if q:
        like = f"%{q.strip()}%"
        query = query.where(User.username.like(like) | User.full_name.like(like))
    total = (await session.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    rows = await session.execute(
        query.order_by(User.full_name).offset((page - 1) * page_size).limit(page_size)
    )
    return rows.scalars().all(), int(total)


async def roles_by_code(session: AsyncSession, codes: set[str]) -> dict[str, Role]:
    result = await session.execute(select(Role).where(Role.code.in_(codes)))
    return {role.code: role for role in result.scalars()}


async def user_role_grants(session: AsyncSession, user_id: int) -> list[RoleGrant]:
    result = await session.execute(
        select(Role.code, UserRole.department_id)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user_id)
        .order_by(Role.code)
    )
    return [RoleGrant(code, dept) for code, dept in result]


async def grants_by_user(
    session: AsyncSession, user_ids: Sequence[int]
) -> dict[int, list[RoleGrant]]:
    """The role grants of many users in one query (the users list)."""
    found: dict[int, list[RoleGrant]] = {uid: [] for uid in user_ids}
    if not user_ids:
        return found
    result = await session.execute(
        select(UserRole.user_id, Role.code, UserRole.department_id)
        .join(Role, Role.id == UserRole.role_id)
        .where(UserRole.user_id.in_(user_ids))
        .order_by(Role.code, UserRole.department_id)
    )
    for uid, code, dept in result:
        found[uid].append(RoleGrant(code, dept))
    return found


async def member_names(session: AsyncSession, member_ids: set[int]) -> dict[int, str]:
    """Names of the members accounts are linked to."""
    from app.modules.members.models import Member  # members import users: avoid a cycle

    if not member_ids:
        return {}
    rows = await session.execute(
        select(Member.id, Member.first_name, Member.middle_name, Member.last_name).where(
            Member.id.in_(member_ids)
        )
    )
    return {mid: " ".join(p for p in (f, m, last) if p) for mid, f, m, last in rows}


async def list_roles_with_permissions(session: AsyncSession) -> list[tuple[Role, list[str]]]:
    roles = (await session.execute(select(Role).order_by(Role.id))).scalars().all()
    links = await session.execute(
        select(RolePermission.role_id, Permission.code)
        .join(Permission, Permission.id == RolePermission.permission_id)
        .order_by(Permission.code)
    )
    by_role: dict[int, list[str]] = {}
    for role_id, code in links:
        by_role.setdefault(role_id, []).append(code)
    return [(role, by_role.get(role.id, [])) for role in roles]


async def list_permissions(session: AsyncSession) -> Sequence[Permission]:
    return (await session.execute(select(Permission).order_by(Permission.code))).scalars().all()
