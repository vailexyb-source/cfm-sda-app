"""Leadership terms, positions and appointments (BR-DEP-02..08)."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

from app.core.fields import OptText60, Text100, Text500
from app.modules.leadership.models import AppointmentStatus, TermStatus
from app.modules.members.models import MembershipStatus

Year = Annotated[int, Field(ge=2000, le=2100)]
MaxHolders = Annotated[int, Field(ge=1, le=999)]
Order = Annotated[int, Field(ge=0, le=9999)]
TermAction = Literal["edit", "activate", "close", "copy", "appoint"]
AppointmentAction = Literal["end", "remove"]


# --- Positions -------------------------------------------------------------------------


class PositionCreate(BaseModel):
    department_id: int | None = Field(None, description="None: a church office")
    code: str = Field(pattern=r"^[A-Z][A-Z0-9_]{1,39}$")
    title_sw: Text100
    title_en: Text100
    is_head: bool = Field(False, description="The department's leader (one holder)")
    max_holders: MaxHolders | None = Field(None, description="None: no limit")
    display_order: Order = 0

    @model_validator(mode="after")
    def _head(self) -> "PositionCreate":
        if self.is_head:
            if self.department_id is None:
                raise ValueError("only a department position can be its head")
            if self.max_holders not in (None, 1):
                raise ValueError("the head position has one holder")
            self.max_holders = 1
        return self


class PositionUpdate(BaseModel):
    """Department, code and head flag are fixed once created."""

    title_sw: Text100 | None = None
    title_en: Text100 | None = None
    max_holders: MaxHolders | None = None
    display_order: Order | None = None
    is_active: bool | None = None


class PositionOut(BaseModel):
    id: int
    department_id: int | None
    department_code: str | None
    department_name_sw: str | None
    department_name_en: str | None
    code: str
    title_sw: str
    title_en: str
    is_head: bool
    max_holders: int | None
    display_order: int
    is_active: bool


# --- Terms -----------------------------------------------------------------------------


class TermCreate(BaseModel):
    term_year: Year
    start_date: date
    end_date: date
    election_date: date | None = None
    board_minute_ref: OptText60 = None

    @model_validator(mode="after")
    def _dates(self) -> "TermCreate":
        if self.end_date <= self.start_date:
            raise ValueError("the term must end after it starts")
        return self


class TermUpdate(BaseModel):
    """A draft can change everything; a current term only its election date and minute."""

    term_year: Year | None = None
    start_date: date | None = None
    end_date: date | None = None
    election_date: date | None = None
    board_minute_ref: OptText60 = None


class TermOut(BaseModel):
    id: int
    term_year: int
    start_date: date
    end_date: date
    election_date: date | None
    board_minute_ref: str | None
    status: TermStatus
    active_appointments: int
    allowed: list[TermAction]


class AppointmentOut(BaseModel):
    id: int
    term_id: int
    term_year: int
    term_status: TermStatus
    position_id: int
    position_code: str
    title_sw: str
    title_en: str
    is_head: bool
    department_id: int | None
    department_code: str | None
    department_name_sw: str | None
    department_name_en: str | None
    member_id: int
    member_no: str
    member_name: str
    member_status: MembershipStatus
    start_date: date
    end_date: date | None
    status: AppointmentStatus
    end_reason: str | None
    board_minute_ref: str | None
    replaces_id: int | None
    allowed: list[AppointmentAction]


class TermDetail(TermOut):
    appointments: list[AppointmentOut]


class Skipped(BaseModel):
    member_name: str
    title_sw: str
    title_en: str
    reason: Literal["MEMBER_NOT_ACTIVE", "POSITION_INACTIVE"]


class CopyResult(BaseModel):
    term: TermDetail
    skipped: list[Skipped]


# --- Appointments ----------------------------------------------------------------------


class AppointmentCreate(BaseModel):
    position_id: int
    member_id: int
    start_date: date | None = Field(
        None, description="Default: the term's start (a draft) or today (the current term)"
    )
    board_minute_ref: OptText60 = None


class AppointmentEnd(BaseModel):
    """A mid-term change (BR-DEP-05): the holder resigned, or was replaced by another
    member, who then starts the day after end_date."""

    status: Literal[AppointmentStatus.RESIGNED, AppointmentStatus.REPLACED]
    end_date: date = Field(description="The last day in the position")
    reason: Text500
    board_minute_ref: OptText60 = None
    replacement_member_id: int | None = None

    @model_validator(mode="after")
    def _replacement(self) -> "AppointmentEnd":
        replaced = self.status == AppointmentStatus.REPLACED
        if replaced != (self.replacement_member_id is not None):
            raise ValueError("a replacement names the new member; a resignation does not")
        return self


class CurrentLeader(BaseModel):
    """A department's leadership in the current term (BR-DEP-04)."""

    appointment_id: int
    position_id: int
    title_sw: str
    title_en: str
    is_head: bool
    member_id: int
    member_no: str
    member_name: str
    phone: str | None = Field(description="Only for readers with members.read")
    start_date: date
