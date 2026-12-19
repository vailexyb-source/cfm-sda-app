from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.fields import Phone
from app.modules.users.models import Language


class RoleGrantIn(BaseModel):
    role_code: str = Field(max_length=40)
    department_id: int | None = Field(
        default=None, description="Only for DEPT_LEADER and ELDER: limits the role"
    )


class RoleGrantOut(BaseModel):
    role_code: str
    department_id: int | None


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    full_name: str
    email: str | None
    phone: str | None
    member_id: int | None
    preferred_language: Language
    is_active: bool
    must_change_password: bool
    mfa_enabled: bool
    locked_until: datetime | None
    last_login_at: datetime | None
    created_at: datetime


class UserDetailOut(UserOut):
    roles: list[RoleGrantOut]
    member_name: str | None = Field(None, description="The linked member's name")


class MeOut(UserDetailOut):
    permissions: dict[str, list[int] | None] = Field(
        description="Permission code -> department ids it is limited to (null = all)"
    )
    requires_mfa: bool


class MeUpdate(BaseModel):
    """What users may change about themselves (System Design §4.4: language per user)."""

    preferred_language: Language | None = None
    phone: Phone = None


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=60, pattern=r"^[A-Za-z0-9._-]+$")
    full_name: str = Field(min_length=1, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)
    member_id: int | None = None
    preferred_language: Language = Language.SW
    temporary_password: str | None = Field(
        default=None,
        max_length=128,
        description="Leave empty to have one generated. The user must change it at first login.",
    )
    roles: list[RoleGrantIn] = Field(default_factory=list)


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)
    member_id: int | None = None
    preferred_language: Language | None = None
    is_active: bool | None = None


class RolesUpdate(BaseModel):
    roles: list[RoleGrantIn]


class TemporaryPasswordOut(BaseModel):
    user: UserDetailOut
    temporary_password: str = Field(description="Shown once. Give it to the user privately.")


class UserPage(BaseModel):
    items: list[UserDetailOut]
    total: int
    page: int
    page_size: int


class RoleOut(BaseModel):
    code: str
    name: str
    description: str | None
    permissions: list[str]


class PermissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    description: str | None
