"""Refresh tokens (Security §3): only the SHA-256 of the opaque token is stored."""

from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.dialects.mysql import CHAR
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import TABLE_OPTS, BigPK, BigUnsigned, CreatedAtMixin, Timestamp


class RefreshToken(CreatedAtMixin, Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_refresh_tokens_hash"),
        Index("ix_refresh_tokens_user", "user_id"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    user_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("users.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(CHAR(64))
    family_id: Mapped[str] = mapped_column(CHAR(36))  # rotation family; reuse => revoke family
    expires_at: Mapped[datetime] = mapped_column(Timestamp)
    revoked_at: Mapped[datetime | None] = mapped_column(Timestamp)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    user_agent: Mapped[str | None] = mapped_column(String(255))


class MfaRecoveryCode(CreatedAtMixin, Base):
    """One-time MFA recovery codes (Security §3): 10 per user, stored as SHA-256 only."""

    __tablename__ = "mfa_recovery_codes"
    __table_args__ = (
        UniqueConstraint("user_id", "code_hash", name="uq_mfa_recovery_codes_user_code"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    user_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("users.id", ondelete="CASCADE"))
    code_hash: Mapped[str] = mapped_column(CHAR(64))
    used_at: Mapped[datetime | None] = mapped_column(Timestamp)
