"""Fund requests: the paper *Fomu ya Maombi ya Fedha* as a workflow (BR-EXP-01..04).

    SUBMITTED --elder--> DEPT_APPROVED --treasurer--> FUNDS_CONFIRMED --pastor--> APPROVED
        |                      |                  \\-> FUNDS_UNAVAILABLE (re-check later)
        +--> REJECTED          +--> CANCELLED (by the applicant, before final approval)

Rules (BR-EXP-03, System Design §3.2): nobody approves their own request, and the person
who did one step cannot do the next (except a funds re-check by the same treasurer).
After approval: the treasurer pays it (a payment voucher, step 5), the recipient confirms
the amount received (step 6) and may account for it, returning what was not spent
(BR-EXP-07). Voiding the voucher before the money is received undoes the payment.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import RequestContext
from app.core.clock import church_today
from app.core.errors import business_rule, conflict, forbidden, not_found
from app.core.numbers import next_number
from app.modules.budgets.service import department_budget
from app.modules.departments.models import Department
from app.modules.expenditure import vouchers
from app.modules.expenditure.balances import department_spent, fiscal_year_start, local_balances
from app.modules.expenditure.models import (
    FundRequest,
    FundRequestAction,
    PaymentVoucher,
    RequestStatus,
    RequestStep,
    StepDecision,
    VoucherStatus,
)
from app.modules.expenditure.schemas import (
    Acknowledge,
    Action,
    ActionOut,
    Disburse,
    FundBalance,
    FundRequestCreate,
    FundRequestDetail,
    FundRequestOut,
    FundsContext,
    Retire,
)
from app.modules.users.repository import Principal

ZERO = Decimal("0.00")

# Those who see every request: the treasurer's funds check, the final approvers and
# whoever pays. Others see their departments' requests (and always their own).
SEE_ALL = (
    "requests.funds_check",
    "requests.approve_final",
    "vouchers.write",
    "vouchers.approve",
    "vouchers.post",
)
SEE_DEPARTMENT = ("requests.create", "requests.approve_dept", "reports.financial")
READERS = SEE_ALL + SEE_DEPARTMENT

CANCELLABLE = (
    RequestStatus.SUBMITTED,
    RequestStatus.DEPT_APPROVED,
    RequestStatus.FUNDS_CONFIRMED,
    RequestStatus.FUNDS_UNAVAILABLE,
)
OPEN = (*CANCELLABLE, RequestStatus.APPROVED)


# --- Who sees what ---------------------------------------------------------------------


def visible_departments(principal: Principal) -> set[int] | None:
    """None: every department. Otherwise these departments (plus the user's own requests)."""
    if any(principal.has(p) for p in SEE_ALL):
        return None
    departments: set[int] = set()
    for permission in SEE_DEPARTMENT:
        if principal.has(permission):
            scope = principal.department_scope(permission)
            if scope is None:
                return None
            departments |= scope
    return departments


def visible(query: Select[FundRequest], principal: Principal) -> Select[FundRequest]:
    departments = visible_departments(principal)
    if departments is None:
        return query
    return query.where(
        or_(
            FundRequest.department_id.in_(departments),
            FundRequest.requester_user_id == principal.user_id,
        )
    )


async def require_request(
    session: AsyncSession, request_id: int, principal: Principal, *, lock: bool = False
) -> FundRequest:
    query = visible(select(FundRequest).where(FundRequest.id == request_id), principal)
    if lock:
        query = query.with_for_update()
    request = (await session.execute(query)).scalar_one_or_none()
    if request is None:
        raise not_found("FUND_REQUEST_NOT_FOUND", "Fund request not found")
    return request


# --- What may happen next --------------------------------------------------------------


@dataclass(frozen=True)
class LastStep:
    step: RequestStep
    actor_user_id: int | None


async def last_steps(session: AsyncSession, ids: Sequence[int]) -> dict[int, LastStep]:
    if not ids:
        return {}
    latest = (
        select(FundRequestAction.fund_request_id, func.max(FundRequestAction.id).label("id"))
        .where(FundRequestAction.fund_request_id.in_(ids))
        .group_by(FundRequestAction.fund_request_id)
        .subquery()
    )
    rows = await session.execute(
        select(
            FundRequestAction.fund_request_id,
            FundRequestAction.step,
            FundRequestAction.actor_user_id,
        ).join(latest, latest.c.id == FundRequestAction.id)
    )
    return {rid: LastStep(step, actor) for rid, step, actor in rows.all()}


def allowed(principal: Principal, request: FundRequest, last: LastStep | None) -> list[Action]:
    me = principal.user_id
    own = request.requester_user_id == me

    def free_for(step: RequestStep) -> bool:
        """The one who did the previous step cannot do the next (re-doing it is fine)."""
        return last is None or last.actor_user_id != me or last.step == step

    out: list[Action] = []
    status = request.status
    if (
        status == RequestStatus.SUBMITTED
        and not own
        and principal.can_for_department("requests.approve_dept", request.department_id)
        and free_for(RequestStep.DEPT_APPROVAL)
    ):
        out += ["dept_approve", "dept_reject"]
    if (
        status in (RequestStatus.DEPT_APPROVED, RequestStatus.FUNDS_UNAVAILABLE)
        and principal.has("requests.funds_check")
        and free_for(RequestStep.FUNDS_CHECK)
    ):
        out.append("funds_check")
    final = (
        not own and principal.has("requests.approve_final") and free_for(RequestStep.FINAL_APPROVAL)
    )
    if final and status == RequestStatus.FUNDS_CONFIRMED:
        out.append("final_approve")
    if final and status in (RequestStatus.FUNDS_CONFIRMED, RequestStatus.FUNDS_UNAVAILABLE):
        out.append("final_reject")
    if own and status in CANCELLABLE:
        out.append("cancel")
    if (
        status == RequestStatus.APPROVED
        and principal.has("vouchers.write")
        and free_for(RequestStep.DISBURSE)
    ):
        out.append("disburse")
    handles = own or principal.has("vouchers.write")
    if status == RequestStatus.DISBURSED and handles:
        out.append("acknowledge")
    if status == RequestStatus.RECEIVED and handles:
        out.append("retire")
    return out


async def require_allowed(
    session: AsyncSession, principal: Principal, request: FundRequest, action: Action
) -> None:
    last = (await last_steps(session, [request.id])).get(request.id)
    if action in allowed(principal, request, last):
        return
    own = request.requester_user_id == principal.user_id
    if action in ("dept_approve", "dept_reject", "final_approve", "final_reject") and own:
        raise business_rule("SELF_APPROVAL_FORBIDDEN", "Someone else must approve your request")
    if last is not None and last.actor_user_id == principal.user_id:
        raise business_rule(
            "CONSECUTIVE_STEP_FORBIDDEN", "Someone else must do the step after yours"
        )
    if action == "cancel" and not own:
        raise forbidden()
    raise conflict("REQUEST_STATE_INVALID", "This request is not at that step")


# --- Output ----------------------------------------------------------------------------


async def outs(session: AsyncSession, requests: Sequence[FundRequest]) -> list[FundRequestOut]:
    ids = {r.department_id for r in requests}
    names = {
        d.id: d
        for d in (await session.execute(select(Department).where(Department.id.in_(ids)))).scalars()
    }
    return [
        FundRequestOut(
            id=r.id,
            request_no=r.request_no,
            request_date=r.request_date,
            department_id=r.department_id,
            department_name_sw=names[r.department_id].name_sw,
            department_name_en=names[r.department_id].name_en,
            requester_user_id=r.requester_user_id,
            requester_name=r.requester_name,
            amount_requested=r.amount_requested,
            purpose=r.purpose,
            needed_by=r.needed_by,
            status=r.status,
            funds_available=r.funds_available,
            amount_approved=r.amount_approved,
            amount_disbursed=r.amount_disbursed,
            amount_received=r.amount_received,
            amount_spent=r.amount_spent,
            amount_returned=r.amount_returned,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in requests
    ]


async def funds_context(session: AsyncSession, request: FundRequest) -> FundsContext:
    balances = await local_balances(session)
    today = church_today()
    year_start = await fiscal_year_start(session, today)
    spent = await department_spent(session, request.department_id, year_start, today)
    budget = await department_budget(session, year_start.year, request.department_id)
    return FundsContext(
        fiscal_year_start=year_start,
        department_spent=spent,
        department_budget=budget,
        budget_left=None if budget is None else budget - spent,
        local_funds=[
            FundBalance(
                fund_account_id=f.id,
                code=f.code,
                name_sw=f.name_sw,
                name_en=f.name_en,
                department_id=f.department_id,
                balance=amount,
            )
            for f, amount in balances
        ],
        local_total=sum((amount for _, amount in balances), ZERO),
    )


async def detail(
    session: AsyncSession, request: FundRequest, principal: Principal
) -> FundRequestDetail:
    await session.refresh(request)
    (out,) = await outs(session, [request])
    actions = (
        await session.execute(
            select(FundRequestAction)
            .where(FundRequestAction.fund_request_id == request.id)
            .order_by(FundRequestAction.id)
        )
    ).scalars()
    last = (await last_steps(session, [request.id])).get(request.id)
    sees_funds = any(
        principal.has(p)
        for p in ("requests.funds_check", "requests.approve_final", "vouchers.write")
    )
    voucher = await active_voucher(session, request.id)
    return FundRequestDetail(
        **out.model_dump(),
        actions=[
            ActionOut(
                step=a.step,
                decision=a.decision,
                amount=a.amount,
                comment=a.comment,
                actor_name=a.actor_name,
                acted_at=a.acted_at,
            )
            for a in actions
        ],
        allowed=allowed(principal, request, last),
        voucher_id=voucher.id if voucher else None,
        voucher_no=voucher.pv_no if voucher else None,
        context=await funds_context(session, request) if sees_funds else None,
    )


# --- Changes ---------------------------------------------------------------------------


def _record(
    session: AsyncSession,
    request: FundRequest,
    principal: Principal,
    ctx: RequestContext,
    step: RequestStep,
    decision: StepDecision,
    *,
    amount: Decimal | None = None,
    comment: str | None = None,
) -> None:
    session.add(
        FundRequestAction(
            fund_request_id=request.id,
            step=step,
            decision=decision,
            amount=amount,
            comment=comment,
            actor_user_id=principal.user_id,
            actor_name=principal.user.full_name,
            ip_address=ctx.ip_address,
        )
    )


async def create(
    session: AsyncSession, body: FundRequestCreate, principal: Principal, ctx: RequestContext
) -> FundRequest:
    department = await session.get(Department, body.department_id)
    if department is None or not department.is_active:
        raise business_rule("DEPARTMENT_NOT_FOUND", "Choose an active department")
    if not principal.can_for_department("requests.create", department.id):
        raise forbidden()
    today = church_today()
    if body.needed_by is not None and body.needed_by < today:
        raise business_rule("NEEDED_BY_IN_PAST", "The date needed cannot be in the past")
    request = FundRequest(
        request_no=await next_number(session, "FUND_REQUEST", today.year, f"FR-{today.year}-"),
        request_date=today,
        department_id=department.id,
        requester_user_id=principal.user_id,
        requester_name=body.requester_name or principal.user.full_name,
        amount_requested=body.amount_requested,
        purpose=body.purpose.strip(),
        needed_by=body.needed_by,
    )
    session.add(request)
    await session.flush()
    _record(
        session,
        request,
        principal,
        ctx,
        RequestStep.SUBMIT,
        StepDecision.DONE,
        amount=body.amount_requested,
    )
    return request


async def act(
    session: AsyncSession,
    request: FundRequest,
    principal: Principal,
    ctx: RequestContext,
    action: Action,
    *,
    comment: str | None = None,
    available: bool | None = None,
    amount: Decimal | None = None,
) -> None:
    await require_allowed(session, principal, request, action)
    if action == "dept_approve":
        request.status = RequestStatus.DEPT_APPROVED
        _record(
            session,
            request,
            principal,
            ctx,
            RequestStep.DEPT_APPROVAL,
            StepDecision.APPROVED,
            comment=comment,
        )
    elif action == "dept_reject":
        request.status = RequestStatus.REJECTED
        _record(
            session,
            request,
            principal,
            ctx,
            RequestStep.DEPT_APPROVAL,
            StepDecision.REJECTED,
            comment=comment,
        )
    elif action == "funds_check":
        if available is None:
            raise TypeError("funds_check needs available")
        request.funds_available = available
        request.status = (
            RequestStatus.FUNDS_CONFIRMED if available else RequestStatus.FUNDS_UNAVAILABLE
        )
        decision = StepDecision.AVAILABLE if available else StepDecision.UNAVAILABLE
        _record(
            session, request, principal, ctx, RequestStep.FUNDS_CHECK, decision, comment=comment
        )
    elif action == "final_approve":
        if amount is None:
            raise TypeError("final_approve needs amount")
        if amount > request.amount_requested:
            raise business_rule(
                "APPROVED_ABOVE_REQUESTED", "The approved amount is more than was requested"
            )
        request.status = RequestStatus.APPROVED
        request.amount_approved = amount
        _record(
            session,
            request,
            principal,
            ctx,
            RequestStep.FINAL_APPROVAL,
            StepDecision.APPROVED,
            amount=amount,
            comment=comment,
        )
    elif action == "final_reject":
        request.status = RequestStatus.REJECTED
        request.amount_approved = ZERO
        _record(
            session,
            request,
            principal,
            ctx,
            RequestStep.FINAL_APPROVAL,
            StepDecision.REJECTED,
            comment=comment,
        )
    elif action == "cancel":
        request.status = RequestStatus.CANCELLED
        _record(
            session, request, principal, ctx, RequestStep.CANCEL, StepDecision.DONE, comment=comment
        )
    await session.flush()


async def awaiting(
    session: AsyncSession, principal: Principal, requests: Sequence[FundRequest]
) -> list[FundRequest]:
    """Requests the user can move on (approve, check, reject): their to-do list."""
    last = await last_steps(session, [r.id for r in requests])
    return [
        r for r in requests if any(a != "cancel" for a in allowed(principal, r, last.get(r.id)))
    ]


# --- Paying out (steps 5 and 6, retirement) --------------------------------------------


async def active_voucher(session: AsyncSession, request_id: int) -> PaymentVoucher | None:
    return (
        await session.execute(
            select(PaymentVoucher).where(
                PaymentVoucher.fund_request_id == request_id,
                PaymentVoucher.status != VoucherStatus.VOID,
            )
        )
    ).scalar_one_or_none()


async def disburse(
    session: AsyncSession,
    request: FundRequest,
    principal: Principal,
    ctx: RequestContext,
    body: Disburse,
) -> PaymentVoucher:
    """Step 5: makes the request's payment voucher, already approved by the request."""
    await require_allowed(session, principal, request, "disburse")
    approved = request.amount_approved or ZERO
    amount = body.amount if body.amount is not None else approved
    if amount > approved:
        raise business_rule(
            "DISBURSE_ABOVE_APPROVED", "The amount paid is more than the amount approved"
        )
    await vouchers.check_payment(session, body)
    await vouchers.check_balance(session, body.fund_account_id, amount)
    approval = (
        await session.execute(
            select(FundRequestAction)
            .where(
                FundRequestAction.fund_request_id == request.id,
                FundRequestAction.step == RequestStep.FINAL_APPROVAL,
                FundRequestAction.decision == StepDecision.APPROVED,
            )
            .order_by(FundRequestAction.id.desc())
            .limit(1)
        )
    ).scalar_one()
    voucher = PaymentVoucher(
        pv_no=await vouchers.new_number(session, body.pv_date),
        pv_date=body.pv_date,
        department_id=request.department_id,
        fund_account_id=body.fund_account_id,
        fund_request_id=request.id,
        payee=body.payee or request.requester_name,
        description=body.description or request.purpose[:500],
        amount=amount,
        payment_method=body.payment_method,
        payment_ref=body.payment_ref,
        bank_account_id=body.bank_account_id,
        status=VoucherStatus.APPROVED,
        prepared_by=principal.user_id,
        approved_by=approval.actor_user_id,
        approved_at=approval.acted_at,
    )
    session.add(voucher)
    await session.flush()
    request.status = RequestStatus.DISBURSED
    request.amount_disbursed = amount
    _record(
        session,
        request,
        principal,
        ctx,
        RequestStep.DISBURSE,
        StepDecision.DONE,
        amount=amount,
        comment=voucher.pv_no,
    )
    await session.flush()
    return voucher


def undo_disbursement(
    session: AsyncSession,
    request: FundRequest,
    principal: Principal,
    voucher: PaymentVoucher,
    reason: str,
) -> None:
    """The voucher was voided before the money was received: the request is approved
    again and can be paid with a new voucher."""
    request.status = RequestStatus.APPROVED
    request.amount_disbursed = None
    session.add(
        FundRequestAction(
            fund_request_id=request.id,
            step=RequestStep.DISBURSE,
            decision=StepDecision.REJECTED,
            amount=voucher.amount,
            comment=f"{voucher.pv_no}: {reason}"[:500],
            actor_user_id=principal.user_id,
            actor_name=principal.user.full_name,
        )
    )


async def acknowledge(
    session: AsyncSession,
    request: FundRequest,
    principal: Principal,
    ctx: RequestContext,
    body: Acknowledge,
) -> None:
    """Step 6: the recipient confirms the amount received ("Nimepokea")."""
    await require_allowed(session, principal, request, "acknowledge")
    if body.amount_received > (request.amount_disbursed or ZERO):
        raise business_rule(
            "RECEIVED_ABOVE_DISBURSED", "The amount received is more than the amount paid"
        )
    request.status = RequestStatus.RECEIVED
    request.amount_received = body.amount_received
    session.add(
        FundRequestAction(
            fund_request_id=request.id,
            step=RequestStep.RECEIVE,
            decision=StepDecision.DONE,
            amount=body.amount_received,
            comment=body.comment,
            actor_user_id=principal.user_id,
            actor_name=body.recipient_name or request.requester_name,
            ip_address=ctx.ip_address,
        )
    )
    await session.flush()


async def retire(
    session: AsyncSession,
    request: FundRequest,
    principal: Principal,
    ctx: RequestContext,
    body: Retire,
) -> None:
    """How the money was used; what was not spent comes back to the fund (BR-EXP-07)."""
    await require_allowed(session, principal, request, "retire")
    if body.amount_spent + body.amount_returned != (request.amount_received or ZERO):
        raise business_rule(
            "RETIRE_TOTAL_MISMATCH", "Spent and returned must add up to the amount received"
        )
    request.status = RequestStatus.RETIRED
    request.amount_spent = body.amount_spent
    request.amount_returned = body.amount_returned
    _record(
        session,
        request,
        principal,
        ctx,
        RequestStep.RETIRE,
        StepDecision.DONE,
        amount=body.amount_spent,
        comment=body.comment,
    )
    await session.flush()
