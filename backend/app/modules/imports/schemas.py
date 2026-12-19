"""Workbook imports: what is kept while the treasurer reviews, and what the API shows."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.imports.models import ImportStatus
from app.modules.receipts.models import GiverType

# --- Kept in import_jobs.content between upload and commit -----------------------------


class Suggestion(BaseModel):
    giver_type: Literal["MEMBER", "HOUSEHOLD"]
    id: int
    name: str
    detail: str | None = None
    score: float = Field(description="1 = the same words; lower = a similar spelling")


class Choice(BaseModel):
    giver_type: GiverType
    member_id: int | None = None
    household_id: int | None = None


class StagedRow(BaseModel):
    row: int = Field(description="The sheet row, as Excel numbers it")
    name: str | None
    receipt_no: str | None
    amounts: dict[str, Decimal] = Field(description="Income category code → amount")
    notes: list[str] = []
    giver_key: str


class StagedWeek(BaseModel):
    key: str
    sheet: str
    row: int
    date_text: str | None
    detected_date: date | None
    week_date: date | None = Field(description="As the treasurer confirmed or corrected it")
    include: bool = True
    columns: dict[str, str] = Field(description="Column letter → income category code")
    rows: list[StagedRow]
    workbook_totals: dict[str, Decimal]
    notes: list[str] = []


class StagedGiver(BaseModel):
    key: str = Field(description="The name as compared (upper case, no punctuation)")
    name: str
    suggestions: list[Suggestion]
    choice: Choice
    automatic: bool = Field(description="The choice was made by the app (exact match)")


class Staged(BaseModel):
    weeks: list[StagedWeek]
    givers: list[StagedGiver]
    empty_weeks: int


# --- API -------------------------------------------------------------------------------


class ImportOut(BaseModel):
    id: int
    file_name: str
    status: ImportStatus
    weeks: int
    receipts: int
    total: Decimal
    batch_ids: list[int]
    created_by_name: str
    created_at: datetime
    finished_at: datetime | None


class ImportPage(BaseModel):
    items: list[ImportOut]


class Problem(BaseModel):
    code: str
    message: str
    week: str | None = Field(default=None, description="The week's key")
    row: int | None = Field(default=None, description="The sheet row")
    blocking: bool = Field(description="True: the import cannot be committed until it is fixed")


class CategoryTotal(BaseModel):
    code: str
    imported: Decimal
    workbook: Decimal | None = Field(description="The workbook's totals row; empty if none")
    difference: Decimal


class WeekOut(BaseModel):
    key: str
    sheet: str
    row: int
    date_text: str | None
    detected_date: date | None
    week_date: date | None
    include: bool
    receipts: int
    total: Decimal
    totals: list[CategoryTotal]
    rows: list[StagedRow]
    notes: list[str]


class GiverOut(StagedGiver):
    rows: int
    total: Decimal


class CategoryName(BaseModel):
    code: str
    name_sw: str
    name_en: str


class ImportDetail(ImportOut):
    empty_weeks: int
    categories: list[CategoryName]
    weeks_detail: list[WeekOut]
    givers: list[GiverOut]
    problems: list[Problem]


class WeekChange(BaseModel):
    key: str
    include: bool | None = None
    week_date: date | None = None


class GiverChange(BaseModel):
    key: str
    choice: Choice


class ImportChanges(BaseModel):
    weeks: list[WeekChange] = Field(default=[], max_length=500)
    givers: list[GiverChange] = Field(default=[], max_length=5000)
