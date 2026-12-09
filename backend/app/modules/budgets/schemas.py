"""Budgets (BR-BUD-01..05)."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.core.fields import OptText100, OptText2000, Text60
from app.modules.budgets.models import BudgetStatus, LineType
from app.modules.finance_config.models import FundType

Year = Annotated[int, Field(ge=2000, le=2100)]
BudgetAction = Literal["edit", "approve", "revise"]
# n% of another income line, by its fund code: "PCT:C_ZAKA:4" (Makambi = 4% of Zaka).
FORMULA = r"^PCT:[A-Z][A-Z0-9_]{1,29}:\d{1,3}(\.\d{1,2})?$"


class BudgetCreate(BaseModel):
    fiscal_year: Year
    notes: OptText2000 = None


class BudgetLineIn(BaseModel):
    line_type: LineType
    fund_account_id: int | None = Field(None, description="INCOME: the fund it budgets")
    department_id: int | None = Field(None, description="EXPENSE: the department")
    label: OptText100 = Field(None, description="INCOME without a fund: its name")
    amount: Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
    formula: Annotated[str | None, Field(pattern=FORMULA)] = Field(
        None, description="PCT:<fund code>:<percent>; the amount is then worked out"
    )


class BudgetLines(BaseModel):
    lines: list[BudgetLineIn] = Field(max_length=300)
    notes: OptText2000 = None


class Approval(BaseModel):
    board_minute_ref: Text60 = Field(description="The board minute that approved it")


class BudgetLineOut(BaseModel):
    id: int
    line_type: LineType
    fund_account_id: int | None
    fund_code: str | None
    fund_type: FundType | None
    department_id: int | None
    department_code: str | None
    name_sw: str
    name_en: str
    label: str | None
    amount: Decimal
    formula: str | None


class BudgetOut(BaseModel):
    id: int
    fiscal_year: int
    revision_no: int
    status: BudgetStatus
    board_minute_ref: str | None
    approved_by_name: str | None
    approved_at: datetime | None
    notes: str | None
    created_by_name: str
    created_at: datetime
    conference_income: Decimal
    local_income: Decimal
    expense: Decimal
    allowed: list[BudgetAction]


class BudgetDetail(BudgetOut):
    lines: list[BudgetLineOut]
