"""Member and household API schemas (BR-MEM-01 to BR-MEM-09)."""

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr

from app.core.fields import (
    OptText60,
    OptText100,
    OptText150,
    OptText255,
    OptText2000,
    Phone,
    Text60,
    Text150,
    Text500,
)
from app.modules.members.models import (
    Gender,
    HouseholdRole,
    JoinMethod,
    MaritalStatus,
    MembershipStatus,
)

Name = Text60
OptName = OptText60

AgeBand = Literal["0-12", "13-18", "19-35", "36-59", "60+", "UNKNOWN"]
AGE_BANDS: tuple[AgeBand, ...] = ("0-12", "13-18", "19-35", "36-59", "60+", "UNKNOWN")

# A new record starts as a member or as a non-member (adherent, child, regular visitor).
# Every other status is reached through a recorded status change (BR-MEM-05).
InitialStatus = Literal[MembershipStatus.ACTIVE, MembershipStatus.NON_MEMBER]


class MemberFields(BaseModel):
    """Editable personal, membership and baptism details. Cross-field rules (dates in
    order, household role needs a household) are checked by the service on the merged
    record, so they hold for partial updates too."""

    middle_name: OptName = None
    date_of_birth: date | None = None
    marital_status: MaritalStatus | None = None
    phone: Phone = None
    alt_phone: Phone = None
    email: EmailStr | None = None
    residence: OptText255 = None
    occupation: OptText100 = None
    household_id: int | None = None
    household_role: HouseholdRole | None = None
    join_method: JoinMethod | None = None
    join_date: date | None = None
    baptism_date: date | None = None
    baptism_place: OptText150 = None
    baptized_by: OptText150 = None
    previous_church_id: int | None = None
    notes: OptText2000 = None


class MemberCreate(MemberFields):
    first_name: Name
    last_name: Name
    gender: Gender
    membership_status: InitialStatus = MembershipStatus.ACTIVE


class MemberUpdate(MemberFields):
    """PATCH: only the fields sent change. Status changes use POST /members/{id}/status."""

    first_name: Name | None = None
    last_name: Name | None = None
    gender: Gender | None = None


class StatusChange(BaseModel):
    status: MembershipStatus
    effective_date: date
    reason: Text500
    board_minute_ref: OptText60 = None


class Ref(BaseModel):
    id: int
    name: str


class StatusHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    from_status: str | None
    to_status: str
    effective_date: date
    reason: str | None
    board_minute_ref: str | None
    changed_by_name: str | None = None
    changed_at: datetime


class MemberListItem(BaseModel):
    id: int
    member_no: str
    first_name: str
    middle_name: str | None
    last_name: str
    full_name: str
    gender: Gender
    age: int | None
    phone: str | None
    membership_status: MembershipStatus
    household: Ref | None


class MemberOut(MemberListItem):
    date_of_birth: date | None
    marital_status: MaritalStatus | None
    alt_phone: str | None
    email: str | None
    residence: str | None
    occupation: str | None
    household_role: HouseholdRole | None
    join_method: JoinMethod | None
    join_date: date | None
    baptism_date: date | None
    baptism_place: str | None
    baptized_by: str | None
    previous_church: Ref | None
    notes: str | None
    created_at: datetime
    updated_at: datetime
    status_history: list[StatusHistoryOut]


class MemberPage(BaseModel):
    items: list[MemberListItem]
    total: int
    page: int
    page_size: int


class DuplicateOut(BaseModel):
    reason: Literal["NAME_AND_BIRTH_DATE", "PHONE", "NAME"]
    member: MemberListItem


class FieldChange(BaseModel):
    field: str
    before: Any
    after: Any
    # For fields that store an id (household, previous church): the name it refers to.
    before_label: str | None = None
    after_label: str | None = None


class HistoryEntry(BaseModel):
    occurred_at: datetime
    action: str
    user_name: str | None
    changes: list[FieldChange]


class MemberStats(BaseModel):
    """Totals by status over all records; the other breakdowns count ACTIVE members."""

    total: int
    by_status: dict[str, int]
    active_by_gender: dict[str, int]
    active_by_age_band: dict[str, int]
    active_by_join_year: dict[str, int]


# --- Households ------------------------------------------------------------------------


class HouseholdCreate(BaseModel):
    name: Text150
    address: OptText255 = None
    phone: Phone = None


class HouseholdUpdate(BaseModel):
    name: Text150 | None = None
    address: OptText255 = None
    phone: Phone = None
    is_active: bool | None = None


class HouseholdOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    address: str | None
    phone: str | None
    is_active: bool
    member_count: int = 0


class HouseholdDetail(HouseholdOut):
    members: list[MemberListItem]


class HouseholdPage(BaseModel):
    items: list[HouseholdOut]
    total: int
    page: int
    page_size: int
