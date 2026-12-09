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


# --- Conference remittances (step 14, BR-BNK-04, BR-RPT-07) ------------------------------

Month = Annotated[int, Field(ge=1, le=12)]
Year = Annotated[int, Field(ge=2000, le=2100)]


class RemittanceLineIn(BaseModel):
    fund_account_id: int = Field(description="A Conference (trust) fund")
    amount: PositiveAmount


class RemittanceCreate(BaseModel):
    period_year: Year
    period_month: Month = Field(description="The month whose trust money is sent")
    remittance_date: date
    reference: OptText60 = None
    bank_account_id: int | None = Field(None, description="The trust account it left from")
    total_amount: PositiveAmount = Field(description="Must equal the lines")
    notes: OptText500 = None
    lines: list[RemittanceLineIn] = Field(min_length=1, max_length=40)


class RemittanceLineOut(BaseModel):
    fund_account_id: int
    code: str
    name_sw: str
    name_en: str
    amount: Decimal


class RemittanceOut(BaseModel):
    id: int
    period_year: int
    period_month: int
    remittance_date: date
    reference: str | None
    bank_account_id: int | None
    bank_account_name: str | None
    total_amount: Decimal
    status: RecordStatus
    notes: str | None
    void_reason: str | None
    voided_by_name: str | None
    voided_at: datetime | None
    created_by_name: str
    created_at: datetime
    lines: list[RemittanceLineOut]


class FundOwed(BaseModel):
    """One Conference fund: owed (posted trust income), remitted and still outstanding."""

    fund_account_id: int
    code: str
    name_sw: str
    name_en: str
    owed: Decimal
    remitted: Decimal
    outstanding: Decimal


class Outstanding(BaseModel):
    """What a month still owes the Conference, fund by fund (batches by their Sabbath)."""

    year: int
    month: int
    funds: list[FundOwed]
    owed: Decimal
    remitted: Decimal
    outstanding: Decimal
    earlier_outstanding: Decimal = Field(description="Still owed for the months before it")


class MonthOwed(BaseModel):
    month: int
    owed: Decimal
    remitted: Decimal
    outstanding: Decimal


class RemittanceStatement(BaseModel):
    """BR-RPT-07: a year's owed vs remitted, by month and by fund."""

    year: int
    months: list[MonthOwed]
    funds: list[FundOwed]
    owed: Decimal
    remitted: Decimal
    outstanding: Decimal
    earlier_outstanding: Decimal = Field(description="Still owed from before the year")
    remittances: list[RemittanceOut]


# --- Bank balances (Salio Halisi Benki, BR-BNK-05) --------------------------------------


class BalanceRecord(BaseModel):
    bank_account_id: int
    as_of_date: date
    balance: Annotated[Decimal, Field(max_digits=14, decimal_places=2)] = Field(
        description="From the statement; may be negative (overdrawn)"
    )
    statement_ref: OptText60 = None


class BalanceOut(BaseModel):
    id: int
    bank_account_id: int
    bank_account_name: str
    institution: str
    fund_type: FundType
    as_of_date: date
    balance: Decimal
    statement_ref: str | None
    created_by_name: str
    created_at: datetime


class BalancePage(BaseModel):
    items: list[BalanceOut]
    total: int
    page: int
    page_size: int


class AccountBalance(BaseModel):
    bank_account_id: int
    name: str
    institution: str
    as_of_date: date | None = Field(description="Its latest recorded balance on or before")
    balance: Decimal | None


class Reconciliation(BaseModel):
    """One fund type: the book balance against what the bank statements say."""

    fund_type: FundType
    book: Decimal = Field(
        description="Trust: posted trust income less remittances. Local: the local fund"
        " balances (posted income less payments plus returns)"
    )
    bank: Decimal = Field(description="Latest recorded balance of each active account")
    difference: Decimal = Field(description="bank - book")
    missing: int = Field(description="Active accounts with no balance recorded yet")
    accounts: list[AccountBalance]


class Reconciliations(BaseModel):
    as_of: date
    conference: Reconciliation
    local: Reconciliation
