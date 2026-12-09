"""Fund requests (BR-EXP-01..04)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.core.fields import OptText150, OptText500, Text500
from app.modules.expenditure.models import RequestStatus, RequestStep, StepDecision

PositiveAmount = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]

# What the signed-in user may do next with a request (the screen shows these buttons).
Action = Literal[
    "dept_approve", "dept_reject", "funds_check", "final_approve", "final_reject", "cancel"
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
    """BR-EXP-04: what the treasurer sees when checking funds. The department's budget
    and its spending to date are added with budgets (step 15) and vouchers (step 13)."""

    local_funds: list[FundBalance] = Field(description="Every active local fund, with balance")
    local_total: Decimal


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
    created_at: datetime
    updated_at: datetime


class FundRequestDetail(FundRequestOut):
    actions: list[ActionOut]
    allowed: list[Action] = Field(description="What the signed-in user may do next")
    context: FundsContext | None = Field(description="For those who check or approve funds")


class FundRequestPage(BaseModel):
    items: list[FundRequestOut]
    total: int
    page: int
    page_size: int
