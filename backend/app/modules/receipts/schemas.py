"""Collection batches and receipts (BR-RCP-01 to BR-RCP-09)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.core.fields import OptText60, OptText150, OptText255, Text500
from app.modules.finance_config.models import FundType
from app.modules.receipts.models import (
    BatchStatus,
    BatchType,
    GiverType,
    PaymentMethod,
    RecordStatus,
)

Amount = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]


# --- Batches ---------------------------------------------------------------------------


class BatchCreate(BaseModel):
    week_ending_date: date = Field(description="The Sabbath of the week (for SABBATH batches)")
    batch_type: BatchType = BatchType.SABBATH
    description: OptText255 = None


class BatchUpdate(BaseModel):
    """DRAFT or REJECTED only. The date can change only while the batch has no receipts:
    their splits were calculated for the old date."""

    week_ending_date: date | None = None
    batch_type: BatchType | None = None
    description: OptText255 = None


class BatchTotals(BaseModel):
    """Sums of the batch's active (not voided) receipts (BRL-04)."""

    receipts: int
    total: Decimal
    conference: Decimal
    local: Decimal
    cash: Decimal = Field(description="Receipts paid in cash: what the counted cash should be")
    difference: Decimal | None = Field(description="cash_counted - cash; null until counted")
    by_category: dict[int, Decimal]


class BatchOut(BaseModel):
    id: int
    week_ending_date: date
    batch_type: BatchType
    description: str | None
    status: BatchStatus
    cash_counted: Decimal | None
    count_details: dict[str, int] | None
    prepared_by: int
    prepared_by_name: str
    submitted_at: datetime | None
    verified_by: int | None
    verified_by_name: str | None
    verified_at: datetime | None
    posted_by_name: str | None
    posted_at: datetime | None
    rejection_reason: str | None
    created_at: datetime
    totals: BatchTotals


class GridCategory(BaseModel):
    """A column of the receipt grid: an income category usable on the batch date."""

    id: int
    code: str
    name_sw: str
    name_en: str
    grid_group: FundType


class ReceiptOut(BaseModel):
    id: int
    line_no: int
    receipt_no: str
    giver_type: GiverType
    member_id: int | None
    household_id: int | None
    giver_name: str
    payment_method: PaymentMethod
    payment_ref: str | None
    lines: dict[int, Decimal] = Field(description="Income category id → amount")
    total_amount: Decimal
    conference_total: Decimal
    local_total: Decimal
    status: RecordStatus
    void_reason: str | None
    voided_at: datetime | None
    voided_by_name: str | None


class BatchDetail(BatchOut):
    categories: list[GridCategory]
    receipts: list[ReceiptOut]


class BatchPage(BaseModel):
    items: list[BatchOut]
    total: int
    page: int
    page_size: int


# --- The grid --------------------------------------------------------------------------


class GridRow(BaseModel):
    id: int | None = Field(default=None, description="Omit for a new row")
    receipt_no: Annotated[str, Field(max_length=30)] | None = Field(
        default=None, description="From the receipt book; empty for an automatic number"
    )
    giver_type: GiverType
    member_id: int | None = None
    household_id: int | None = None
    giver_name: OptText150 = Field(default=None, description="Visitors and loose offerings")
    payment_method: PaymentMethod = PaymentMethod.CASH
    payment_ref: OptText60 = None
    lines: dict[int, Amount] = Field(description="Income category id → amount; 0 = empty cell")


class GridSave(BaseModel):
    """The whole grid: rows in order. Saved rows left out are removed (DRAFT only)."""

    rows: list[GridRow] = Field(max_length=1000)


Denomination = Annotated[str, Field(pattern=r"^\d{1,6}$")]
Pieces = Annotated[int, Field(ge=0)]


class CashCount(BaseModel):
    """Either the denominations (note or coin value → how many) or just the total."""

    count_details: dict[Denomination, Pieces] | None = None
    cash_counted: Amount | None = None


class Verify(BaseModel):
    note: Annotated[str, Field(max_length=500)] | None = Field(
        default=None, description="Required when the counted cash differs from the cash receipts"
    )


class Reason(BaseModel):
    reason: Text500


# --- Lookups ---------------------------------------------------------------------------


class Giver(BaseModel):
    giver_type: Literal["MEMBER", "HOUSEHOLD"]
    id: int
    name: str
    detail: str | None = Field(description="Member number, or the household's address")


class NumberCheck(BaseModel):
    taken: bool
    batch_id: int | None


class NumberGaps(BaseModel):
    """Pre-printed receipt numbers (digits only) in a range: which are not used."""

    from_no: int
    to_no: int
    used: int
    missing: list[int]
