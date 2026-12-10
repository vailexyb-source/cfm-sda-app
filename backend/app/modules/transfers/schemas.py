"""Membership transfers (BR-TRF-01..07)."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.core.fields import OptText40, OptText60, OptText500, OptText2000, Text60, Text500
from app.modules.church.schemas import ChurchOut
from app.modules.members.models import MembershipStatus
from app.modules.members.schemas import MemberCreate
from app.modules.transfers.models import Direction, TransferStatus

TransferAction = Literal["approve", "send_letter", "complete", "reject", "cancel", "letter"]


class TransferOutCreate(BaseModel):
    """BR-TRF-01: an active member asks to move to another church."""

    member_id: int
    other_church_id: int = Field(description="The receiving church (from /churches)")
    request_date: date
    reason: OptText500 = None
    notes: OptText2000 = None


class TransferInCreate(BaseModel):
    """BR-TRF-05: someone arriving from another church. Either a record that exists (a
    non-member, an inactive or a former member) or a new person, who is registered as a
    non-member until the board votes them in."""

    member_id: int | None = None
    new_member: MemberCreate | None = None
    other_church_id: int = Field(description="The church they come from")
    request_date: date
    reason: OptText500 = None
    notes: OptText2000 = None

    @model_validator(mode="after")
    def _who(self) -> "TransferInCreate":
        if (self.member_id is None) == (self.new_member is None):
            raise ValueError("give either member_id or new_member")
        return self


class TransferApproval(BaseModel):
    board_vote_date: date
    board_minute_ref: Text60


class LetterSent(BaseModel):
    letter_date: date


class Completion(BaseModel):
    """OUT: the day the receiving church confirmed. IN: the day the board voted them in,
    with the details of the letter received."""

    completed_date: date
    board_minute_ref: OptText60 = None
    letter_no: OptText40 = Field(None, description="IN: the other church's letter number")
    letter_date: date | None = Field(None, description="IN: the date of that letter")


class Closing(BaseModel):
    reason: Text500
    board_minute_ref: OptText60 = None


class TransferOut(BaseModel):
    id: int
    direction: Direction
    status: TransferStatus
    member_id: int
    member_no: str
    member_name: str
    member_status: MembershipStatus
    other_church: ChurchOut
    request_date: date
    reason: str | None
    board_vote_date: date | None
    board_minute_ref: str | None
    letter_no: str | None
    letter_date: date | None
    completed_date: date | None
    close_reason: str | None
    notes: str | None
    created_at: datetime
    created_by_name: str | None
    allowed: list[TransferAction]
