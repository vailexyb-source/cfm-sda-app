"""Unit tests for app.core.security (no database)."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import get_settings
from app.core.security import (
    TokenPurpose,
    create_access_token,
    decode_access_token,
    decrypt_secret,
    encrypt_secret,
    hash_password,
    new_recovery_code,
    normalize_recovery_code,
    password_problems,
    verify_password,
)
from app.modules.auth.service import LOCK_MAX, _lock_duration


class TestPasswordPolicy:
    def test_accepts_a_passphrase(self) -> None:
        assert password_problems("mvua ya leo ni nyingi", "juma") == []

    @pytest.mark.parametrize(
        ("password", "problem"),
        [
            ("short1", "PASSWORD_TOO_SHORT"),
            ("x" * 129, "PASSWORD_TOO_LONG"),
            ("password123", "PASSWORD_TOO_COMMON"),
            ("QWERTYUIOP", "PASSWORD_TOO_COMMON"),
            ("aaaaaaaaaaaa", "PASSWORD_TOO_COMMON"),
            ("juma-mwema-2026", "PASSWORD_CONTAINS_USERNAME"),
        ],
    )
    def test_rejects(self, password: str, problem: str) -> None:
        assert problem in password_problems(password, "juma")


class TestPasswordHashing:
    def test_round_trip(self) -> None:
        hashed = hash_password("mvua ya leo ni nyingi")
        assert hashed.startswith("$argon2id$")
        assert verify_password("mvua ya leo ni nyingi", hashed)[0] is True
        assert verify_password("wrong password!", hashed)[0] is False

    def test_uses_at_least_64_mib_and_3_iterations(self) -> None:
        params = hash_password("anything long enough").split("$")[3]
        settings = dict(p.split("=") for p in params.split(","))
        assert int(settings["m"]) >= 65536
        assert int(settings["t"]) >= 3

    def test_unknown_user_check_returns_false(self) -> None:
        assert verify_password("anything", None) == (False, None)


class TestAccessTokens:
    def test_round_trip(self) -> None:
        token = create_access_token(42, 3, TokenPurpose.ACCESS)
        claims = decode_access_token(token)
        assert claims is not None
        assert (claims.user_id, claims.token_version, claims.purpose) == (
            42,
            3,
            TokenPurpose.ACCESS,
        )

    def test_rejects_tampered_token(self) -> None:
        token = create_access_token(42, 0, TokenPurpose.ACCESS)
        assert (
            decode_access_token(token[:-2] + ("A" if token[-2] != "A" else "B") + token[-1]) is None
        )

    def test_rejects_other_key(self) -> None:
        now = datetime.now(UTC)
        forged = jwt.encode(
            {
                "sub": "1",
                "iat": now,
                "exp": now + timedelta(minutes=5),
                "jti": "x",
                "ver": 0,
                "pur": "access",
            },
            "some-other-secret-that-is-long-enough-123",
            algorithm="HS256",
        )
        assert decode_access_token(forged) is None

    def test_rejects_expired_token(self) -> None:
        past = datetime.now(UTC) - timedelta(hours=1)
        expired = jwt.encode(
            {
                "sub": "1",
                "iat": past,
                "exp": past + timedelta(minutes=15),
                "jti": "x",
                "ver": 0,
                "pur": "access",
            },
            get_settings().jwt_key(),
            algorithm="HS256",
        )
        assert decode_access_token(expired) is None

    def test_rejects_alg_none(self) -> None:
        unsigned = jwt.encode(
            {"sub": "1", "iat": 0, "exp": 9999999999, "jti": "x", "ver": 0, "pur": "access"},
            key=None,
            algorithm="none",
        )
        assert decode_access_token(unsigned) is None


class TestSecretEncryption:
    def test_round_trip(self) -> None:
        blob = encrypt_secret("JBSWY3DPEHPK3PXP", "mfa:user:1")
        assert b"JBSWY3DPEHPK3PXP" not in blob
        assert decrypt_secret(blob, "mfa:user:1") == "JBSWY3DPEHPK3PXP"

    def test_ciphertext_is_bound_to_its_row(self) -> None:
        blob = encrypt_secret("JBSWY3DPEHPK3PXP", "mfa:user:1")
        with pytest.raises(Exception):  # noqa: B017  (cryptography InvalidTag)
            decrypt_secret(blob, "mfa:user:2")


class TestLockout:
    def test_lock_doubles_and_is_capped(self) -> None:
        assert _lock_duration(5) == timedelta(minutes=15)
        assert _lock_duration(10) == timedelta(minutes=30)
        assert _lock_duration(15) == timedelta(minutes=60)
        assert _lock_duration(500) == LOCK_MAX


def test_recovery_codes_normalize() -> None:
    code = new_recovery_code()
    assert len(code) == 11 and code[5] == "-"
    assert normalize_recovery_code(f" {code.lower()} ") == code.replace("-", "")
