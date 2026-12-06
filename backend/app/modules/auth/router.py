"""/auth routes. The refresh token travels only in an httpOnly, SameSite=Strict cookie
scoped to /api/v1/auth; the access token is returned in the body (Security §3, §6.1)."""

from typing import Annotated

from fastapi import APIRouter, Cookie, Header, Response, status

from app.core.config import get_settings
from app.core.errors import ApiError
from app.modules.auth import service
from app.modules.auth.dependencies import ContextDep, SelfDep, SessionDep
from app.modules.auth.schemas import (
    LoginRequest,
    MfaSetupResponse,
    MfaVerifyRequest,
    MfaVerifyResponse,
    PasswordChangeRequest,
    TokenResponse,
)

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE = "cfm_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth"

RefreshCookie = Annotated[str | None, Cookie(alias=REFRESH_COOKIE)]


def _set_refresh_cookie(response: Response, tokens: service.SessionTokens) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        tokens.refresh_token,
        max_age=get_settings().refresh_token_hours * 3600,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=get_settings().secure_cookies,
        samesite="strict",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        REFRESH_COOKIE,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=get_settings().secure_cookies,
        samesite="strict",
    )


def _token_response(response: Response, tokens: service.SessionTokens) -> TokenResponse:
    _set_refresh_cookie(response, tokens)
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(
        access_token=tokens.access_token, expires_in=tokens.expires_in, purpose=tokens.purpose
    )


@router.post("/login")
async def login(
    body: LoginRequest, response: Response, session: SessionDep, ctx: ContextDep
) -> TokenResponse:
    tokens = await service.login(session, ctx, body.username, body.password, body.otp)
    return _token_response(response, tokens)


@router.post("/refresh")
async def refresh(
    response: Response,
    session: SessionDep,
    ctx: ContextDep,
    cfm_refresh: RefreshCookie = None,
    x_requested_with: Annotated[str | None, Header()] = None,
) -> TokenResponse:
    # Extra CSRF guard: a cross-site form cannot set this header (Security §6.1).
    if not x_requested_with:
        raise ApiError(400, "MISSING_HEADER", "X-Requested-With header required")
    try:
        tokens = await service.refresh(session, ctx, cfm_refresh)
    except ApiError:
        _clear_refresh_cookie(response)
        raise
    return _token_response(response, tokens)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response, session: SessionDep, ctx: ContextDep, cfm_refresh: RefreshCookie = None
) -> None:
    await service.logout(session, ctx, cfm_refresh)
    _clear_refresh_cookie(response)


@router.post("/password/change")
async def change_password(
    body: PasswordChangeRequest,
    response: Response,
    session: SessionDep,
    ctx: ContextDep,
    self_: SelfDep,
) -> TokenResponse:
    principal, _ = self_
    tokens = await service.change_password(
        session, ctx, principal, body.current_password, body.new_password
    )
    return _token_response(response, tokens)


@router.post("/mfa/setup")
async def mfa_setup(session: SessionDep, ctx: ContextDep, self_: SelfDep) -> MfaSetupResponse:
    principal, _ = self_
    secret, uri = await service.mfa_setup(session, ctx, principal)
    return MfaSetupResponse(secret=secret, otpauth_uri=uri)


@router.post("/mfa/verify")
async def mfa_verify(
    body: MfaVerifyRequest,
    response: Response,
    session: SessionDep,
    ctx: ContextDep,
    self_: SelfDep,
) -> MfaVerifyResponse:
    principal, _ = self_
    codes, tokens = await service.mfa_verify(session, ctx, principal, body.otp)
    base = _token_response(response, tokens)
    return MfaVerifyResponse(**base.model_dump(), recovery_codes=codes)
