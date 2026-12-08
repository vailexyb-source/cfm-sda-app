"""Bank deposits and collected-vs-banked (BR-BNK-02, BR-BNK-03)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field

from app.core.fields import OptText60, OptText150, OptText500
from app.modules.finance_config.models import FundType
from app.modules.receipts.models import BatchStatus, BatchType, RecordStatus

PositiveAmount = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]


class DepositBatchIn(BaseModel):
    batch_id: int
    amount: PositiveAmount = Field(description="Part of the deposit that comes from this batch")


class DepositCreate(BaseModel):
    bank_account_id: int = Field(description="Its fund type (Conference or Local) is the deposit's")
    deposit_date: date
    amount: PositiveAmount = Field(description="The slip total: must equal the batch amounts")
    slip_no: OptText60 = None
    deposited_by: OptText150 = None
    notes: OptText500 = None
    batches: list[DepositBatchIn] = Field(min_length=1, max_length=60)


class DepositBatchOut(BaseModel):
    batch_id: int
    week_ending_date: date
    batch_type: BatchType
    description: str | None
    amount: Decimal


class DepositOut(BaseModel):
    id: int
    bank_account_id: int
    bank_account_name: str
    institution: str
    fund_type: FundType
    deposit_date: date
    amount: Decimal
    slip_no: str | None
    deposited_by: str | None
    notes: str | None
    status: RecordStatus
    void_reason: str | None
    voided_by_name: str | None
    voided_at: datetime | None
    created_by_name: str
    created_at: datetime
    batches: list[DepositBatchOut]


class DepositPage(BaseModel):
    items: list[DepositOut]
    total: int
    page: int
    page_size: int


class Banking(BaseModel):
    """One fund type of a batch, week or month. difference = collected - banked (Tofauti)."""

    collected: Decimal
    banked: Decimal
    difference: Decimal


class BatchBanking(BaseModel):
    batch_id: int
    week_ending_date: date
    batch_type: BatchType
    description: str | None
    status: BatchStatus
    conference: Banking
    local: Banking


class WeekBanking(BaseModel):
    week_ending_date: date = Field(description="The Saturday that ends the week")
    conference: Banking
    local: Banking


class CollectedVsBanked(BaseModel):
    """Verified and posted batches dated in the range, by batch, by week and in total."""

    from_date: date
    to_date: date
    batches: list[BatchBanking]
    weeks: list[WeekBanking]
    conference: Banking
    local: Banking
