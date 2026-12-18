"""Finance configuration API schemas (BR-CFG-01 to BR-CFG-04)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.core.fields import Text100, Text500
from app.modules.finance_config.models import BankAccountType, FundType, ProposalStatus

Code = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{1,29}$")]
Order = Annotated[int, Field(ge=0, le=9999)]


# --- Fund accounts ---------------------------------------------------------------------


class FundAccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name_sw: str
    name_en: str
    fund_type: FundType
    department_id: int | None
    display_order: int
    is_active: bool


class FundAccountCreate(BaseModel):
    code: Code
    name_sw: Text100
    name_en: Text100
    fund_type: FundType
    department_id: int | None = None
    display_order: Order = 0


class FundAccountUpdate(BaseModel):
    """The code and type are fixed once created: reports group by them."""

    name_sw: Text100 | None = None
    name_en: Text100 | None = None
    department_id: int | None = None
    display_order: Order | None = None
    is_active: bool | None = None


# --- Income categories and their split rules -------------------------------------------


class RuleOut(BaseModel):
    id: int
    fund_account_id: int
    fund_code: str
    fund_name_sw: str
    fund_name_en: str
    fund_type: FundType
    percentage: Decimal
    receives_remainder: bool
    effective_from: date
    effective_to: date | None


class IncomeCategoryOut(BaseModel):
    id: int
    code: str
    name_sw: str
    name_en: str
    grid_group: FundType
    display_order: int
    is_active: bool
    current_rules: list[RuleOut] = Field(description="The split in effect today (church time)")
    pending_proposal_id: int | None = None


class IncomeCategoryCreate(BaseModel):
    """A new category has no split until a split proposal for it is approved."""

    code: Code
    name_sw: Text100
    name_en: Text100
    grid_group: FundType
    display_order: Order = 0


class IncomeCategoryUpdate(BaseModel):
    """The code and grid group are fixed once created."""

    name_sw: Text100 | None = None
    name_en: Text100 | None = None
    display_order: Order | None = None
    is_active: bool | None = None


# --- Split-rule proposals (treasurer proposes, pastor approves) ------------------------


class ProposalLineIn(BaseModel):
    fund_account_id: int
    percentage: Decimal = Field(gt=0, le=100, decimal_places=2)
    receives_remainder: bool = False


class ProposalCreate(BaseModel):
    effective_from: date
    reason: Text500
    lines: list[ProposalLineIn] = Field(min_length=1, max_length=20)


class ProposalLineOut(BaseModel):
    fund_account_id: int
    fund_code: str
    fund_name_sw: str
    fund_name_en: str
    fund_type: FundType
    percentage: Decimal
    receives_remainder: bool


class ProposalOut(BaseModel):
    id: int
    income_category_id: int
    category_code: str
    category_name_sw: str
    category_name_en: str
    effective_from: date
    reason: str
    status: ProposalStatus
    proposed_by: int
    proposed_by_name: str
    created_at: datetime
    decided_by_name: str | None
    decided_at: datetime | None
    decision_note: str | None
    lines: list[ProposalLineOut]
    current_rules: list[RuleOut] = Field(
        description="The category's split in effect today, to compare with the proposal"
    )


class ProposalDecision(BaseModel):
    note: Text500 | None = None


class ProposalRejection(BaseModel):
    note: Text500


class CategoryRules(BaseModel):
    """A category's whole split history, newest first, and its open proposal."""

    category: IncomeCategoryOut
    rules: list[RuleOut]
    proposals: list[ProposalOut]


# --- Bank accounts ---------------------------------------------------------------------


class BankAccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    institution: str
    account_type: BankAccountType
    account_no_last4: str | None
    fund_type: FundType
    is_active: bool


Last4 = Annotated[str, Field(pattern=r"^\d{4}$", description="Last 4 digits only (Security §6)")]


class BankAccountCreate(BaseModel):
    name: Text100
    institution: Text100
    account_type: BankAccountType
    account_no_last4: Last4 | None = None
    fund_type: FundType


class BankAccountUpdate(BaseModel):
    name: Text100 | None = None
    institution: Text100 | None = None
    account_no_last4: Last4 | None = None
    is_active: bool | None = None


# --- Opening balances (G10) ------------------------------------------------------------

SignedAmount = Annotated[Decimal, Field(max_digits=14, decimal_places=2)]


class OpeningLineIn(BaseModel):
    fund_account_id: int
    amount: SignedAmount = Field(
        description="A local fund's money in hand; for a Conference fund, the amount still owed"
    )


class OpeningBalancesIn(BaseModel):
    as_of_date: date = Field(description="The day the amounts stand at, at its end")
    lines: list[OpeningLineIn] = Field(max_length=200)


class OpeningLineOut(BaseModel):
    fund_account_id: int
    code: str
    name_sw: str
    name_en: str
    fund_type: FundType
    is_active: bool
    amount: Decimal


class OpeningBalancesOut(BaseModel):
    as_of_date: date | None = Field(description="Null until opening balances are entered")
    lines: list[OpeningLineOut] = Field(description="Every fund, zero when none was entered")
    conference_total: Decimal
    local_total: Decimal
    updated_at: datetime | None
    updated_by_name: str | None
    editable: bool = Field(
        description="False once the month after the day is closed, or for a reader without"
        " finance.config"
    )
