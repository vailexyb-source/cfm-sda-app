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


# --- Income & Expenditure vs Budget, year to date (BR-RPT-04, BRL-13) -------------------


class BudgetLineYtd(BaseModel):
    """One income or expense line. Income variance = actual - budget to date; expense
    variance = budget to date - actual (the workbook's signs: positive is good)."""

    code: str | None = Field(description="Fund or department code; None for a named line")
    name_sw: str
    name_en: str
    actual: Decimal
    budget_annual: Decimal
    budget_ytd: Decimal = Field(description="Annual budget x months elapsed / 12")
    variance: Decimal


class BudgetSection(BaseModel):
    lines: list[BudgetLineYtd]
    actual: Decimal
    budget_annual: Decimal
    budget_ytd: Decimal
    variance: Decimal


class BudgetUsed(BaseModel):
    id: int
    revision_no: int
    board_minute_ref: str | None


class IncomeExpenditureReport(BaseModel):
    """Taarifa ya Mapato na Matumizi ya Mwezi: the year to date against the budget."""

    year: int
    month: int
    church_name: str
    fiscal_year: int
    fiscal_start: date
    through: date = Field(description="The last day of the report month")
    months_elapsed: int = Field(description="m in annual x m / 12 (BRL-13)")
    budget: BudgetUsed | None = Field(description="The year's approved budget, if any")
    conference: BudgetSection
    local: BudgetSection
    expense: BudgetSection
    balance: Decimal = Field(description="Salio: local income less spending, year to date")
    bank_balance: Decimal | None = Field(
        description="Salio Halisi Benki: latest recorded balances of the local accounts on or"
        " before `through` (None: none recorded)"
    )
    bank_as_of: date | None = Field(description="The latest of those balance dates")
    bank_missing: int = Field(description="Active local accounts with no balance recorded")
    reconciliation_difference: Decimal | None = Field(description="bank_balance - balance")
    generated_at: datetime
