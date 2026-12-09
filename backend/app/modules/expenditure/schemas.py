"""Fund requests (BR-EXP-01..04)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.core.fields import OptText60, OptText150, OptText500, Text150, Text500
from app.modules.expenditure.models import (
    RequestStatus,
    RequestStep,
    StepDecision,
    VoucherStatus,
)
from app.modules.receipts.models import PaymentMethod

PositiveAmount = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]

# What the signed-in user may do next with a request (the screen shows these buttons).
Action = Literal[
    "dept_approve",
    "dept_reject",
    "funds_check",
    "final_approve",
    "final_reject",
    "cancel",
    "disburse",
    "acknowledge",
    "retire",
]


class FundRequestCreate(BaseModel):
    department_id: int
    amount_requested: PositiveAmount
    purpose: Annotated[str, Field(min_length=3, max_length=2000)]
    needed_by: date | None = None
    requester_name: OptText150 = Field(
        None, description="The applicant, when the treasurer enters the form for someone"
    )


class Comment(BaseModel):
    comment: OptText500 = None


class Rejection(BaseModel):
    comment: Text500


class FundsCheck(BaseModel):
    available: bool = Field(description='"Fedha ipo" (true) or "Fedha haipo" (false)')
    comment: OptText500 = None


class FinalApproval(BaseModel):
    amount_approved: PositiveAmount = Field(description="At most the amount requested")
    comment: OptText500 = None


class ActionOut(BaseModel):
    step: RequestStep
    decision: StepDecision
    amount: Decimal | None
    comment: str | None
    actor_name: str
    acted_at: datetime


class FundBalance(BaseModel):
    fund_account_id: int
    code: str
    name_sw: str
    name_en: str
    department_id: int | None
    balance: Decimal


class FundsContext(BaseModel):
    """BR-EXP-04: what the treasurer sees when checking funds."""

    local_funds: list[FundBalance] = Field(description="Every active local fund, with balance")
    local_total: Decimal
    fiscal_year_start: date
    department_spent: Decimal = Field(
        description="The department's posted payments this financial year, less returns"
    )
    department_budget: Decimal | None = Field(
        description="Its line in this year's approved budget (None: no approved budget)"
    )
    budget_left: Decimal | None = Field(description="department_budget - department_spent")


class FundRequestOut(BaseModel):
    id: int
    request_no: str
    request_date: date
    department_id: int
    department_name_sw: str
    department_name_en: str
    requester_user_id: int
    requester_name: str
    amount_requested: Decimal
    purpose: str
    needed_by: date | None
    status: RequestStatus
    funds_available: bool | None
    amount_approved: Decimal | None
    amount_disbursed: Decimal | None
    amount_received: Decimal | None
    amount_spent: Decimal | None
    amount_returned: Decimal | None
    created_at: datetime
    updated_at: datetime


class FundRequestDetail(FundRequestOut):
    actions: list[ActionOut]
    voucher_id: int | None = Field(description="The voucher that paid it (not void)")
    voucher_no: str | None
    allowed: list[Action] = Field(description="What the signed-in user may do next")
    context: FundsContext | None = Field(description="For those who check or approve funds")


class FundRequestPage(BaseModel):
    items: list[FundRequestOut]
    total: int
    page: int
    page_size: int


# --- Payment vouchers (step 13) ---------------------------------------------------------

VoucherAction = Literal["approve", "post", "void"]


class Payment(BaseModel):
    pv_date: date
    fund_account_id: int = Field(description="The local fund it is paid from (BRL-06)")
    payment_method: PaymentMethod
    payment_ref: OptText60 = None
    bank_account_id: int | None = Field(None, description="A local bank account, if any")


class VoucherCreate(Payment):
    """A voucher raised directly, e.g. for a utility bill (BR-EXP-06)."""

    department_id: int = Field(description="The expense column in the Matumizi register")
    payee: Text150
    description: Text500
    amount: PositiveAmount


class Disburse(Payment):
    """Step 5: the treasurer pays an approved request, which makes its voucher."""

    amount: PositiveAmount | None = Field(None, description="Default: the approved amount")
    payee: OptText150 = Field(None, description="Default: the applicant")
    description: OptText500 = Field(None, description="Default: the request's purpose")


class Acknowledge(BaseModel):
    """Step 6: the recipient confirms what they received."""

    amount_received: PositiveAmount
    recipient_name: OptText150 = Field(None, description="Default: the applicant")
    comment: OptText500 = None


class Retire(BaseModel):
    """How the money was used, and what came back unspent (BR-EXP-07)."""

    amount_spent: Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
    amount_returned: Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
    comment: OptText500 = None


class VoucherOut(BaseModel):
    id: int
    pv_no: str
    pv_date: date
    department_id: int
    department_name_sw: str
    department_name_en: str
    fund_account_id: int
    fund_name_sw: str
    fund_name_en: str
    fund_request_id: int | None
    request_no: str | None
    payee: str
    description: str
    amount: Decimal
    payment_method: PaymentMethod
    payment_ref: str | None
    bank_account_id: int | None
    bank_account_name: str | None
    status: VoucherStatus
    prepared_by_name: str
    approved_by_name: str | None
    approved_at: datetime | None
    posted_by_name: str | None
    posted_at: datetime | None
    void_reason: str | None
    voided_by_name: str | None
    voided_at: datetime | None
    created_at: datetime
    allowed: list[VoucherAction] = Field(description="What the signed-in user may do next")


class VoucherPage(BaseModel):
    items: list[VoucherOut]
    total: int
    page: int
    page_size: int


class DepartmentTotal(BaseModel):
    department_id: int
    name_sw: str
    name_en: str
    amount: Decimal


class ExpenditureRegister(BaseModel):
    """Matumizi ya Kanisa Mahalia (BR-EXP-09, BR-RPT-03): posted vouchers of a period."""

    from_date: date
    to_date: date
    vouchers: list[VoucherOut]
    by_department: list[DepartmentTotal]
    total: Decimal
