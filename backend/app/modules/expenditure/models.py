"""Fund requests, their approval steps and payment vouchers (Database Design §3.8).

A request follows the paper *Fomu ya Maombi ya Fedha*; each step is a row in
fund_request_actions with who acted, when, the decision and a comment. Money leaves a
local fund only through a posted payment voucher (BRL-06).
"""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import (
    NOW,
    TABLE_OPTS,
    BigPK,
    BigUnsigned,
    Money,
    Timestamp,
    TimestampsMixin,
    str_enum,
)
from app.modules.receipts.models import PaymentMethod


class RequestStatus(StrEnum):
    SUBMITTED = "SUBMITTED"
    DEPT_APPROVED = "DEPT_APPROVED"
    FUNDS_CONFIRMED = "FUNDS_CONFIRMED"
    FUNDS_UNAVAILABLE = "FUNDS_UNAVAILABLE"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    DISBURSED = "DISBURSED"
    RECEIVED = "RECEIVED"
    RETIRED = "RETIRED"
    CANCELLED = "CANCELLED"


class RequestStep(StrEnum):
    SUBMIT = "SUBMIT"
    DEPT_APPROVAL = "DEPT_APPROVAL"
    FUNDS_CHECK = "FUNDS_CHECK"
    FINAL_APPROVAL = "FINAL_APPROVAL"
    DISBURSE = "DISBURSE"
    RECEIVE = "RECEIVE"
    RETIRE = "RETIRE"
    CANCEL = "CANCEL"


class StepDecision(StrEnum):
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    AVAILABLE = "AVAILABLE"
    UNAVAILABLE = "UNAVAILABLE"
    DONE = "DONE"


class FundRequest(TimestampsMixin, Base):
    __tablename__ = "fund_requests"
    __table_args__ = (
        UniqueConstraint("request_no", name="uq_fund_requests_no"),
        Index("ix_fund_requests_status", "status"),
        Index("ix_fund_requests_dept", "department_id", "request_date"),
        CheckConstraint("amount_requested > 0", name="amount_requested_positive"),
        CheckConstraint(
            "amount_approved IS NULL OR amount_approved >= 0", name="amount_approved_range"
        ),
        CheckConstraint(
            "amount_disbursed IS NULL OR amount_disbursed <= amount_approved",
            name="disbursed_within_approved",
        ),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    request_no: Mapped[str] = mapped_column(String(30))  # "Na. ya Fomu"
    request_date: Mapped[date] = mapped_column(Date)
    department_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("departments.id"))
    requester_user_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    # "Jina": the applicant, who may differ from the user when the treasurer enters it.
    requester_name: Mapped[str] = mapped_column(String(150))
    amount_requested: Mapped[Decimal] = mapped_column(Money)
    purpose: Mapped[str] = mapped_column(Text)  # "Madhumuni"
    needed_by: Mapped[date | None] = mapped_column(Date)
    status: Mapped[RequestStatus] = mapped_column(
        str_enum(RequestStatus), server_default=RequestStatus.SUBMITTED.value
    )
    funds_available: Mapped[bool | None] = mapped_column()
    amount_approved: Mapped[Decimal | None] = mapped_column(Money)
    amount_disbursed: Mapped[Decimal | None] = mapped_column(Money)
    amount_received: Mapped[Decimal | None] = mapped_column(Money)
    amount_spent: Mapped[Decimal | None] = mapped_column(Money)  # retirement (BR-EXP-07)
    amount_returned: Mapped[Decimal | None] = mapped_column(Money)


class FundRequestAction(Base):
    """One row per step of the paper form (sections 2 to 6)."""

    __tablename__ = "fund_request_actions"
    __table_args__ = (Index("ix_fra_request", "fund_request_id", "acted_at"), TABLE_OPTS)

    id: Mapped[BigPK]
    fund_request_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("fund_requests.id"))
    step: Mapped[RequestStep] = mapped_column(str_enum(RequestStep))
    decision: Mapped[StepDecision] = mapped_column(str_enum(StepDecision))
    amount: Mapped[Decimal | None] = mapped_column(Money)
    comment: Mapped[str | None] = mapped_column(String(500))
    # NULL when a recipient who is not a user acknowledges receipt.
    actor_user_id: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    actor_name: Mapped[str] = mapped_column(String(150))  # printed name ("Jina")
    acted_at: Mapped[datetime] = mapped_column(Timestamp, server_default=NOW)
    ip_address: Mapped[str | None] = mapped_column(String(45))


class VoucherStatus(StrEnum):
    DRAFT = "DRAFT"
    APPROVED = "APPROVED"
    POSTED = "POSTED"
    VOID = "VOID"


class PaymentVoucher(TimestampsMixin, Base):
    """A payment out of a local fund (BR-EXP-05, BR-EXP-06, BRL-06).

    DRAFT -> APPROVED (pastor or head elder, not the preparer) -> POSTED (treasurer), or
    VOID with a reason. A voucher paying a fund request starts APPROVED: the approval
    happened in the request. At most one voucher of a request is not void (service rule;
    a voided one stays linked).
    """

    __tablename__ = "payment_vouchers"
    __table_args__ = (
        UniqueConstraint("pv_no", name="uq_pv_no"),
        Index("ix_pv_date", "pv_date"),
        Index("ix_pv_dept_date", "department_id", "pv_date"),
        Index("ix_pv_fund_request", "fund_request_id"),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("approved_by IS NULL OR approved_by <> prepared_by", name="maker_checker"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    pv_no: Mapped[str] = mapped_column(String(30))
    pv_date: Mapped[date] = mapped_column(Date)
    department_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("departments.id"))
    fund_account_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("fund_accounts.id"))
    fund_request_id: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("fund_requests.id"))
    payee: Mapped[str] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(String(500))  # "Maelezo"
    amount: Mapped[Decimal] = mapped_column(Money)
    payment_method: Mapped[PaymentMethod] = mapped_column(str_enum(PaymentMethod))
    payment_ref: Mapped[str | None] = mapped_column(String(60))
    bank_account_id: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("bank_accounts.id"))
    status: Mapped[VoucherStatus] = mapped_column(
        str_enum(VoucherStatus), server_default=VoucherStatus.DRAFT.value
    )
    prepared_by: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    approved_by: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(Timestamp)
    posted_by: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    posted_at: Mapped[datetime | None] = mapped_column(Timestamp)
    void_reason: Mapped[str | None] = mapped_column(String(500))
    voided_by: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    voided_at: Mapped[datetime | None] = mapped_column(Timestamp)
