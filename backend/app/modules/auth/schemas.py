from pydantic import BaseModel, Field

from app.core.security import TokenPurpose


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=60)
    password: str = Field(min_length=1, max_length=128)
    otp: str | None = Field(default=None, max_length=20, description="TOTP or recovery code")


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105  (OAuth token type)
    expires_in: int
    purpose: TokenPurpose = Field(
        description="access, or a limited token: password_change / mfa_setup"
    )


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


class MfaSetupResponse(BaseModel):
    secret: str
    otpauth_uri: str


class MfaVerifyRequest(BaseModel):
    otp: str = Field(min_length=6, max_length=10)


class MfaVerifyResponse(TokenResponse):
    recovery_codes: list[str] = Field(description="Shown once. Store them somewhere safe.")
