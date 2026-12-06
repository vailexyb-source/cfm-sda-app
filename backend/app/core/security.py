"""Password hashing, password policy, JWT access tokens, refresh tokens and secret encryption.

Security §3: Argon2id (memory >= 64 MiB, time cost >= 3), 15-minute HS256 access tokens
with `ver` (token version), opaque 256-bit refresh tokens stored as SHA-256 only, and
AES-256-GCM for MFA secrets.
"""

import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any

import jwt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.config import get_settings

# --- Time ------------------------------------------------------------------------------


def utcnow() -> datetime:
    """Naive UTC, matching the DATETIME(6) columns (Database Design §1 rule 6)."""
    return datetime.now(UTC).replace(tzinfo=None)


# --- Passwords -----------------------------------------------------------------------

_password_hash = PasswordHash((Argon2Hasher(time_cost=3, memory_cost=65536, parallelism=2),))

# A verify against this keeps the response time the same when the username is unknown.
_DUMMY_HASH = _password_hash.hash(secrets.token_urlsafe(16))

MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 128  # bounds hashing cost per request

# Small built-in deny list. TODO(security): replace with a full common-password list
# (Security §3 asks for one) before go-live.
_COMMON_PASSWORDS = frozenset(
    {
        "1234567890",
        "12345678910",
        "0123456789",
        "0987654321",
        "1111111111",
        "password12",
        "password123",
        "password1234",
        "passw0rd123",
        "qwertyuiop",
        "qwerty12345",
        "qwerty123456",
        "asdfghjkl1",
        "iloveyou12",
        "welcome123",
        "admin12345",
        "administrator",
        "changeme123",
        "letmein1234",
        "abcdefghij",
        "abc1234567",
        "mungumwema",
        "yesuniwangu",
        "tanzania123",
        "sabato12345",
        "kanisa12345",
    }
)


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str | None) -> tuple[bool, str | None]:
    """Returns (valid, new_hash). new_hash is set when parameters were raised (rehash)."""
    if password_hash is None:
        _password_hash.verify(password, _DUMMY_HASH)
        return False, None
    return _password_hash.verify_and_update(password, password_hash)


def password_problems(password: str, username: str | None = None) -> list[str]:
    """Policy (Security §3): >= 10 characters, passphrases allowed, not a common password."""
    problems: list[str] = []
    if len(password) < MIN_PASSWORD_LENGTH:
        problems.append("PASSWORD_TOO_SHORT")
    if len(password) > MAX_PASSWORD_LENGTH:
        problems.append("PASSWORD_TOO_LONG")
    lowered = password.lower()
    if lowered in _COMMON_PASSWORDS or len(set(lowered)) < 4:
        problems.append("PASSWORD_TOO_COMMON")
    if username and username.lower() in lowered:
        problems.append("PASSWORD_CONTAINS_USERNAME")
    return problems


# --- Access tokens (JWT) -------------------------------------------------------------


class TokenPurpose(StrEnum):
    """What an access token allows. Only ACCESS reaches normal endpoints."""

    ACCESS = "access"
    PASSWORD_CHANGE = "password_change"  # noqa: S105  # nosec B105
    MFA_SETUP = "mfa_setup"  # role requires MFA, not yet enrolled


@dataclass(frozen=True)
class AccessClaims:
    user_id: int
    token_version: int
    purpose: TokenPurpose
    jti: str


JWT_ALGORITHM = "HS256"


def create_access_token(user_id: int, token_version: int, purpose: TokenPurpose) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
        "jti": uuid.uuid4().hex,
        "ver": token_version,
        "pur": purpose.value,
    }
    return jwt.encode(payload, settings.jwt_key(), algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> AccessClaims | None:
    try:
        payload = jwt.decode(
            token,
            get_settings().jwt_key(),
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "exp", "iat", "jti", "ver", "pur"]},
        )
        return AccessClaims(
            user_id=int(payload["sub"]),
            token_version=int(payload["ver"]),
            purpose=TokenPurpose(payload["pur"]),
            jti=str(payload["jti"]),
        )
    except (jwt.PyJWTError, ValueError, KeyError):
        return None


# --- Refresh tokens and one-time codes -----------------------------------------------


def new_opaque_token() -> str:
    """256-bit random token for the refresh cookie."""
    return secrets.token_urlsafe(32)


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def new_recovery_code() -> str:
    """Ten random base32 characters shown as XXXXX-XXXXX (50 bits each)."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    raw = "".join(secrets.choice(alphabet) for _ in range(10))
    return f"{raw[:5]}-{raw[5:]}"


def normalize_recovery_code(code: str) -> str:
    return code.strip().upper().replace(" ", "").replace("-", "")


# --- Secret encryption (AES-256-GCM) -------------------------------------------------

_KEY_VERSION = b"\x01"  # first byte of every ciphertext, so keys can be rotated later


def encrypt_secret(plaintext: str, context: str) -> bytes:
    """`context` is bound as associated data (e.g. "mfa:user:12") so a ciphertext
    copied to another row will not decrypt."""
    nonce = secrets.token_bytes(12)
    sealed = AESGCM(get_settings().aes_key()).encrypt(nonce, plaintext.encode(), context.encode())
    return _KEY_VERSION + nonce + sealed


def decrypt_secret(blob: bytes, context: str) -> str:
    if blob[:1] != _KEY_VERSION:
        raise ValueError("unknown encryption key version")
    nonce, sealed = blob[1:13], blob[13:]
    return AESGCM(get_settings().aes_key()).decrypt(nonce, sealed, context.encode()).decode()
