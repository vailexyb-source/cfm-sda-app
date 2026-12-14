"""Baptism events and the people baptized (BR-BAP-01..05)."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, model_validator

from app.core.fields import OptText150, OptText2000, Text150
from app.modules.members.models import Gender, MembershipStatus
from app.modules.members.schemas import MemberCreate

EventAction = Literal["edit", "add_candidate"]


class EventCreate(BaseModel):
    """BR-BAP-01: a baptism that took place."""

    event_date: date
    location: Text150
    officiating_pastor: Text150
    notes: OptText2000 = None


class EventUpdate(BaseModel):
    """PATCH: once people are recorded, only the notes change (their records carry the
    event's date, place and pastor)."""

    event_date: date | None = None
    location: OptText150 = None
    officiating_pastor: OptText150 = None
    notes: OptText2000 = None


class CandidateAdd(BaseModel):
    """BR-BAP-02/03: a new person, registered as a member joined by baptism, or a record
    that exists (a non-member such as a child or adherent, or a former member)."""

    member_id: int | None = None
    new_member: MemberCreate | None = None

    @model_validator(mode="after")
    def _who(self) -> "CandidateAdd":
        if (self.member_id is None) == (self.new_member is None):
            raise ValueError("give either member_id or new_member")
        return self


class BaptismRecordOut(BaseModel):
    id: int
    baptism_event_id: int
    event_date: date
    location: str
    officiating_pastor: str
    member_id: int
    member_no: str
    member_name: str
    gender: Gender
    date_of_birth: date | None
    member_status: MembershipStatus
    certificate_no: str
    created_at: datetime


class EventSummary(BaseModel):
    id: int
    event_date: date
    location: str
    officiating_pastor: str
    notes: str | None
    baptized: int
    created_by_name: str | None


class EventOut(EventSummary):
    records: list[BaptismRecordOut]
    allowed: list[EventAction]
