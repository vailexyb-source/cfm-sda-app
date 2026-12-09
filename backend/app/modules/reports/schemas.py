"""Report bodies (System Design §3.3)."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.modules.finance_config.models import FundType
from app.modules.receipts.models import BatchStatus, BatchType


class ReportLine(BaseModel):
    fund_account_id: int
    code: str
    name_sw: str
    name_en: str
    weeks: list[Decimal] = Field(description="One amount per week, in the order of `weeks`")
    total: Decimal


class FundSection(BaseModel):
    """Fedha za Amana (CONFERENCE) or Fedha za Kanisa Mahalia (LOCAL)."""

    fund_type: FundType
    lines: list[ReportLine]
    collected: list[Decimal] = Field(description="Jumla, per week")
    collected_total: Decimal
    banked: list[Decimal] = Field(description="Zilizopelekwa Benki, per week")
    banked_total: Decimal
    difference: list[Decimal] = Field(description="Tofauti = collected - banked, per week")
    difference_total: Decimal


class PendingBatch(BaseModel):
    """A batch of the month that is not posted, so not in the report."""

    batch_id: int
    week_ending_date: date
    batch_type: BatchType
    description: str | None
    status: BatchStatus


class MonthlyConferenceReport(BaseModel):
    """Taarifa ya Mwezi ya Fedha za Amana na Kanisa Mahalia (BR-RPT-02)."""

    year: int
    month: int
    church_name: str
    district_name: str | None
    conference_name: str | None
    weeks: list[date] = Field(description="Every Saturday of the month: the report's columns")
    conference: FundSection
    local: FundSection
    income: list[Decimal] = Field(description="Jumla ya Mapato (trust + local), per week")
    income_total: Decimal
    pending_batches: list[PendingBatch]
    generated_at: datetime
