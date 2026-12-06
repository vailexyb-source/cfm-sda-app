"""Login, refresh-token rotation, logout, password change and MFA enrolment (Security §3)."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

import pyotp
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.audit import RequestContext
from app.core.config import get_settings
from app.core.errors import ApiError, business_rule, unauthorized
from app.core.security import (
    TokenPurpose,
    create_access_token,
    decrypt_secret,
    encrypt_secret,
    hash_password,
    new_opaque_token,
    new_recovery_code,
    normalize_recovery_code,
    password_problems,
    sha256_hex,
    utcnow,
    verify_password,
)
from app.modules.auth.models import MfaRecoveryCode, RefreshToken
from app.modules.users.models import User
from app.modules.users.repository import (
    Principal,
    get_user,
    get_user_by_username,
    load_principal,
)

LOCK_THRESHOLD = 5  # failed attempts before a lock
LOCK_BASE = timedelta(minutes=15)  # doubles with each further lock
LOCK_MAX = timedelta(hours=24)
IDLE_LIMIT = timedelta(minutes=30)  # refresh refused after this long without one
RECOVERY_CODE_COUNT = 10
MFA_ISSUER = "CFM Mikongeni"

INVALID_LOGIN = "Invalid username or password"


@dataclass(frozen=True)
class SessionTokens:
    access_token: str
    refresh_token: str
    refresh_expires_at: datetime
    purpose: TokenPurpose
    expires_in: int


def _invalid_login() -> ApiError:
    return unauthorized("INVALID_CREDENTIALS", INVALID_LOGIN)


def _mfa_context(user_id: int) -> str:
    return f"mfa:user:{user_id}"


def token_purpose(principal: Principal) -> TokenPurpose:
    if principal.user.must_change_password:
        return TokenPurpose.PASSWORD_CHANGE
    if principal.requires_mfa and not principal.user.mfa_enabled:
        return TokenPurpose.MFA_SETUP
    return TokenPurpose.ACCESS


async def _issue(
    session: AsyncSession,
    ctx: RequestContext,
    principal: Principal,
    *,
    family_id: str | None = None,
    expires_at: datetime | None = None,
) -> SessionTokens:
    """New access token plus a new refresh token row. Rotation keeps the family and its
    absolute expiry, so one login lasts at most REFRESH_TOKEN_HOURS."""
    settings = get_settings()
    raw = new_opaque_token()
    expiry = expires_at or utcnow() + timedelta(hours=settings.refresh_token_hours)
    session.add(
        RefreshToken(
            user_id=principal.user_id,
            token_hash=sha256_hex(raw),
            family_id=family_id or str(uuid.uuid4()),
            expires_at=expiry,
            ip_address=ctx.ip_address,
            user_agent=ctx.user_agent,
        )
    )
    purpose = token_purpose(principal)
    return SessionTokens(
        access_token=create_access_token(principal.user_id, principal.user.token_version, purpose),
        refresh_token=raw,
        refresh_expires_at=expiry,
        purpose=purpose,
        expires_in=settings.access_token_minutes * 60,
    )


async def _revoke_all_sessions(session: AsyncSession, user_id: int) -> None:
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


async def end_all_sessions(session: AsyncSession, user: User) -> None:
    """Invalidate every access token (version bump) and refresh token of a user."""
    user.token_version += 1
    await _revoke_all_sessions(session, user.id)


def _lock_duration(failed_count: int) -> timedelta:
    locks = max(failed_count // LOCK_THRESHOLD, 1)
    duration: timedelta = LOCK_BASE * (1 << min(locks - 1, 16))
    return min(duration, LOCK_MAX)


async def _record_failure(
    session: AsyncSession, ctx: RequestContext, user: User, reason: str
) -> None:
    user.failed_login_count += 1
    after: dict[str, object] = {"reason": reason, "failed_login_count": user.failed_login_count}
    if user.failed_login_count % LOCK_THRESHOLD == 0:
        user.locked_until = utcnow() + _lock_duration(user.failed_login_count)
        after["locked_until"] = user.locked_until.isoformat()
    audit.record(
        session,
        ctx,
        action="LOGIN_FAILED",
        entity_type="user",
        entity_id=user.id,
        user_id=user.id,
        after=after,
    )
    await session.commit()


async def _check_second_factor(session: AsyncSession, user: User, otp: str | None) -> bool | None:
    """True/False for a checked code, None when no code was sent."""
    if not otp:
        return None
    code = otp.strip().replace(" ", "")
    if code.isdigit() and user.mfa_secret_enc:
        secret = decrypt_secret(user.mfa_secret_enc, _mfa_context(user.id))
        return pyotp.TOTP(secret).verify(code, valid_window=1)
    # Otherwise treat it as a one-time recovery code.
    result = await session.execute(
        select(MfaRecoveryCode)
        .where(
            MfaRecoveryCode.user_id == user.id,
            MfaRecoveryCode.code_hash == sha256_hex(normalize_recovery_code(code)),
            MfaRecoveryCode.used_at.is_(None),
        )
        .with_for_update()
    )
    recovery = result.scalar_one_or_none()
    if recovery is None:
        return False
    recovery.used_at = utcnow()
    return True


async def login(
    session: AsyncSession, ctx: RequestContext, username: str, password: str, otp: str | None
) -> SessionTokens:
    user = await get_user_by_username(session, username)
    if user is None:
        verify_password(password, None)  # same work as a real check: no username probing
        audit.record(
            session,
            ctx,
            action="LOGIN_FAILED",
            entity_type="user",
            after={"reason": "UNKNOWN_USER", "username": username[:60]},
        )
        await session.commit()
        raise _invalid_login()

    valid, new_hash = verify_password(password, user.password_hash)
    if user.locked_until is not None and user.locked_until > utcnow():
        audit.record(
            session,
            ctx,
            action="LOGIN_FAILED",
            entity_type="user",
            entity_id=user.id,
            user_id=user.id,
            after={"reason": "LOCKED"},
        )
        await session.commit()
        raise _invalid_login()
    if not user.is_active:
        audit.record(
            session,
            ctx,
            action="LOGIN_FAILED",
            entity_type="user",
            entity_id=user.id,
            user_id=user.id,
            after={"reason": "INACTIVE"},
        )
        await session.commit()
        raise _invalid_login()
    if not valid:
        await _record_failure(session, ctx, user, "BAD_PASSWORD")
        raise _invalid_login()

    if user.mfa_enabled:
        second_factor = await _check_second_factor(session, user, otp)
        if second_factor is None:
            # Only reachable with the right password, so this reveals nothing new.
            raise unauthorized("MFA_REQUIRED", "Enter the code from your authenticator app")
        if not second_factor:
            await _record_failure(session, ctx, user, "BAD_OTP")
            raise unauthorized("MFA_INVALID", "Invalid verification code")

    if new_hash:
        user.password_hash = new_hash
    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = utcnow()
    principal = await load_principal(session, user)
    tokens = await _issue(session, ctx, principal)
    audit.record(
        session,
        ctx,
        action="LOGIN",
        entity_type="user",
        entity_id=user.id,
        user_id=user.id,
        after={"purpose": tokens.purpose.value},
    )
    await session.commit()
    return tokens


async def refresh(
    session: AsyncSession, ctx: RequestContext, raw_token: str | None
) -> SessionTokens:
    if not raw_token:
        raise unauthorized("REFRESH_INVALID", "Session expired")
    result = await session.execute(
        select(RefreshToken)
        .where(RefreshToken.token_hash == sha256_hex(raw_token))
        .with_for_update()
    )
    token = result.scalar_one_or_none()
    if token is None:
        raise unauthorized("REFRESH_INVALID", "Session expired")

    now = utcnow()
    if token.revoked_at is not None:
        # An old token came back: it was stolen or replayed. End the whole family.
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == token.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        audit.record(
            session,
            ctx,
            action="TOKEN_REUSE",
            entity_type="user",
            entity_id=token.user_id,
            user_id=token.user_id,
            after={"family_id": token.family_id},
        )
        await session.commit()
        raise unauthorized("REFRESH_INVALID", "Session expired")

    user = await get_user(session, token.user_id)
    idle = now - token.created_at > IDLE_LIMIT
    locked = user is not None and user.locked_until is not None and user.locked_until > now
    if token.expires_at <= now or idle or user is None or not user.is_active or locked:
        token.revoked_at = now
        await session.commit()
        raise unauthorized("REFRESH_INVALID", "Session expired")

    token.revoked_at = now
    principal = await load_principal(session, user)
    tokens = await _issue(
        session, ctx, principal, family_id=token.family_id, expires_at=token.expires_at
    )
    await session.commit()
    return tokens


async def logout(session: AsyncSession, ctx: RequestContext, raw_token: str | None) -> None:
    if not raw_token:
        return
    result = await session.execute(
        select(RefreshToken).where(RefreshToken.token_hash == sha256_hex(raw_token))
    )
    token = result.scalar_one_or_none()
    if token is None:
        return
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == token.family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    audit.record(
        session,
        ctx,
        action="LOGOUT",
        entity_type="user",
        entity_id=token.user_id,
        user_id=token.user_id,
    )
    await session.commit()


async def change_password(
    session: AsyncSession,
    ctx: RequestContext,
    principal: Principal,
    current_password: str,
    new_password: str,
) -> SessionTokens:
    user = principal.user
    valid, _ = verify_password(current_password, user.password_hash)
    if not valid:
        raise business_rule("CURRENT_PASSWORD_WRONG", "Current password is incorrect")
    problems = password_problems(new_password, user.username)
    if problems:
        raise business_rule(problems[0], "New password does not meet the policy")
    same, _ = verify_password(new_password, user.password_hash)
    if same:
        raise business_rule("PASSWORD_UNCHANGED", "Choose a different password")

    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    user.password_changed_at = utcnow()
    await end_all_sessions(session, user)
    audit.record(
        session,
        ctx,
        action="PASSWORD_CHANGE",
        entity_type="user",
        entity_id=user.id,
        user_id=user.id,
    )
    tokens = await _issue(session, ctx, principal)
    await session.commit()
    return tokens


async def mfa_setup(
    session: AsyncSession, ctx: RequestContext, principal: Principal
) -> tuple[str, str]:
    """Start (or restart) enrolment: a new secret, stored encrypted, not yet enabled."""
    user = principal.user
    if user.mfa_enabled:
        raise business_rule("MFA_ALREADY_ENABLED", "Two-step verification is already on")
    secret = pyotp.random_base32()
    user.mfa_secret_enc = encrypt_secret(secret, _mfa_context(user.id))
    audit.record(
        session,
        ctx,
        action="MFA_SETUP_STARTED",
        entity_type="user",
        entity_id=user.id,
        user_id=user.id,
    )
    await session.commit()
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.username, issuer_name=MFA_ISSUER)
    return secret, uri


async def mfa_verify(
    session: AsyncSession, ctx: RequestContext, principal: Principal, otp: str
) -> tuple[list[str], SessionTokens]:
    """Finish enrolment: check the first code, enable MFA, issue recovery codes once."""
    user = principal.user
    if user.mfa_enabled:
        raise business_rule("MFA_ALREADY_ENABLED", "Two-step verification is already on")
    if user.mfa_secret_enc is None:
        raise business_rule("MFA_SETUP_NOT_STARTED", "Start two-step verification setup first")
    secret = decrypt_secret(user.mfa_secret_enc, _mfa_context(user.id))
    if not pyotp.TOTP(secret).verify(otp.strip().replace(" ", ""), valid_window=1):
        raise business_rule("MFA_INVALID", "Invalid verification code")

    user.mfa_enabled = True
    codes = [new_recovery_code() for _ in range(RECOVERY_CODE_COUNT)]
    await session.execute(delete(MfaRecoveryCode).where(MfaRecoveryCode.user_id == user.id))
    session.add_all(
        MfaRecoveryCode(user_id=user.id, code_hash=sha256_hex(normalize_recovery_code(c)))
        for c in codes
    )
    await end_all_sessions(session, user)
    audit.record(
        session,
        ctx,
        action="MFA_ENABLED",
        entity_type="user",
        entity_id=user.id,
        user_id=user.id,
    )
    tokens = await _issue(session, ctx, principal)
    await session.commit()
    return codes, tokens
