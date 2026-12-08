"""FastAPI dependencies: who is calling, and may they do this? (Security §4)

Deny by default: every route other than the public auth routes depends on `require(...)`
or `current_principal`. Tokens issued for a forced password change or MFA enrolment only
pass `self_principal`, which the /auth and /me routes use.
"""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import RequestContext
from app.core.database import get_session
from app.core.errors import forbidden, unauthorized
from app.core.security import AccessClaims, TokenPurpose, decode_access_token
from app.modules.users.repository import Principal, get_user, load_principal

_bearer = HTTPBearer(auto_error=False)

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def request_context(request: Request) -> RequestContext:
    return RequestContext.from_request(request)


ContextDep = Annotated[RequestContext, Depends(request_context)]


async def _authenticate(
    session: AsyncSession, credentials: HTTPAuthorizationCredentials | None
) -> tuple[Principal, AccessClaims]:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized()
    claims = decode_access_token(credentials.credentials)
    if claims is None:
        raise unauthorized("TOKEN_INVALID", "Invalid or expired token")
    user = await get_user(session, claims.user_id)
    # A changed token_version (force logout, password change) invalidates old tokens.
    if user is None or not user.is_active or user.token_version != claims.token_version:
        raise unauthorized("TOKEN_INVALID", "Invalid or expired token")
    return await load_principal(session, user), claims


async def self_principal(
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> tuple[Principal, AccessClaims]:
    """Any valid token, including limited ones (password change, MFA enrolment)."""
    return await _authenticate(session, credentials)


SelfDep = Annotated[tuple[Principal, AccessClaims], Depends(self_principal)]


async def current_principal(self_: SelfDep) -> Principal:
    principal, claims = self_
    if claims.purpose is TokenPurpose.PASSWORD_CHANGE:
        raise forbidden("PASSWORD_CHANGE_REQUIRED", "You must change your password first")
    if claims.purpose is TokenPurpose.MFA_SETUP:
        raise forbidden("MFA_SETUP_REQUIRED", "You must set up two-step verification first")
    return principal


PrincipalDep = Annotated[Principal, Depends(current_principal)]


def require(permission: str) -> Callable[[Principal], Awaitable[Principal]]:
    """`Depends(require("receipts.verify"))`: the caller must hold the permission
    (for any department; endpoints check department scope on the record itself)."""

    async def dependency(principal: PrincipalDep) -> Principal:
        if not principal.has(permission):
            raise forbidden()
        return principal

    dependency.__name__ = f"require_{permission.replace('.', '_')}"
    return dependency


def require_unscoped(permission: str) -> Callable[[Principal], Awaitable[Principal]]:
    """Like `require`, but a department-limited grant is not enough. Used where records
    cannot yet be matched to a department (members, until department membership exists
    in Phase 3), so a department leader never sees the whole register."""

    async def dependency(principal: PrincipalDep) -> Principal:
        if not principal.has(permission) or principal.department_scope(permission) is not None:
            raise forbidden()
        return principal

    dependency.__name__ = f"require_unscoped_{permission.replace('.', '_')}"
    return dependency


def require_any(*permissions: str) -> Callable[[Principal], Awaitable[Principal]]:
    """The caller must hold at least one of the permissions (e.g. the treasurer who
    proposes a split change and the pastor who approves it both see proposals)."""

    async def dependency(principal: PrincipalDep) -> Principal:
        if not any(principal.has(p) for p in permissions):
            raise forbidden()
        return principal

    dependency.__name__ = "require_any_" + "_".join(p.replace(".", "_") for p in permissions)
    return dependency
