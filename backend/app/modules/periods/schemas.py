"""Month close (BR-PRD-01, BR-PRD-02)."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.modules.periods.models import PeriodStatus


class Readiness(BaseModel):
    """What still stops the month from closing (empty lists and zeros: ready)."""

    ended: bool = Field(description="The month is over (in church time)")
    unposted_batches: int = Field(description="Batches of the month not yet posted")
    unposted_vouchers: int = Field(description="Vouchers of the month still draft or approved")
    unbanked_conference: Decimal = Field(description="Posted trust money not yet banked")
    unbanked_local: Decimal = Field(description="Posted local money not yet banked")
    ready: bool


class PeriodOut(BaseModel):
    year: int
    month: int
    status: PeriodStatus
    closed_by_name: str | None
    closed_at: datetime | None
    reopened_by_name: str | None
    reopened_at: datetime | None
    reopen_reason: str | None
    readiness: Readiness | None = Field(description="Only for open months")


class Reopen(BaseModel):
    reason: str = Field(
        min_length=10,
        max_length=500,
        description="Why the month is reopened, and that the Pastor asked for it (BR-PRD-02)",
    )
