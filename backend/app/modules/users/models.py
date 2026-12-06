"""Users, roles and permissions (Database Design §3.1, Security §4)."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import Boolean, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.mysql import VARBINARY
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import (
    NOW,
    TABLE_OPTS,
    BigPK,
    BigUnsigned,
    IntUnsigned,
    SmallUnsigned,
    Timestamp,
    TimestampsMixin,
    str_enum,
)


class Language(StrEnum):
    SW = "sw"
    EN = "en"


class User(TimestampsMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("username", name="uq_users_username"),
        UniqueConstraint("email", name="uq_users_email"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    # users <-> members is a cycle (via attachments.uploaded_by); add this FK after both exist.
    member_id: Mapped[int | None] = mapped_column(
        BigUnsigned, ForeignKey("members.id", use_alter=True, name="fk_users_member_id_members")
    )
    username: Mapped[str] = mapped_column(String(60))
    email: Mapped[str | None] = mapped_column(String(150))
    phone: Mapped[str | None] = mapped_column(String(30))
    full_name: Mapped[str] = mapped_column(String(150))
    password_hash: Mapped[str] = mapped_column(String(255))  # Argon2id
    preferred_language: Mapped[Language] = mapped_column(str_enum(Language), server_default="sw")
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="1")
    must_change_password: Mapped[bool] = mapped_column(Boolean, server_default="1")
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, server_default="0")
    mfa_secret_enc: Mapped[bytes | None] = mapped_column(VARBINARY(255))  # AES-GCM
    # Incremented by admin "force logout"; access tokens carry it as the `ver` claim.
    token_version: Mapped[int] = mapped_column(IntUnsigned, server_default="0")
    failed_login_count: Mapped[int] = mapped_column(SmallUnsigned, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(Timestamp)
    last_login_at: Mapped[datetime | None] = mapped_column(Timestamp)
    password_changed_at: Mapped[datetime | None] = mapped_column(Timestamp)


class Role(Base):
    __tablename__ = "roles"
    __table_args__ = (UniqueConstraint("code", name="uq_roles_code"), TABLE_OPTS)

    id: Mapped[int] = mapped_column(SmallUnsigned, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str | None] = mapped_column(String(255))


class Permission(Base):
    __tablename__ = "permissions"
    __table_args__ = (UniqueConstraint("code", name="uq_permissions_code"), TABLE_OPTS)

    id: Mapped[int] = mapped_column(SmallUnsigned, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(80))
    description: Mapped[str | None] = mapped_column(String(255))


class RolePermission(Base):
    __tablename__ = "role_permissions"
    __table_args__ = (TABLE_OPTS,)

    role_id: Mapped[int] = mapped_column(
        SmallUnsigned, ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True
    )
    permission_id: Mapped[int] = mapped_column(
        SmallUnsigned, ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True
    )


class UserRole(Base):
    __tablename__ = "user_roles"
    __table_args__ = (
        UniqueConstraint("user_id", "role_id", "department_id", name="uq_user_roles"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    user_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("users.id", ondelete="CASCADE"))
    role_id: Mapped[int] = mapped_column(SmallUnsigned, ForeignKey("roles.id"))
    # Scope: DEPT_LEADER / ELDER limited to this department.
    department_id: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("departments.id"))
    granted_by: Mapped[int | None] = mapped_column(BigUnsigned)
    granted_at: Mapped[datetime] = mapped_column(Timestamp, server_default=NOW)
