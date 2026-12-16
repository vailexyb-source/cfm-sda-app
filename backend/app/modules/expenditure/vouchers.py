"""Payment vouchers and the expenditure register (BR-EXP-05..09, BRL-06..08).

    DRAFT --pastor or head elder (not the preparer)--> APPROVED --treasurer--> POSTED
      \\________________________ VOID (with a reason) ________________________/

Money leaves the books only when a voucher is posted, only from an active local fund that
holds enough, and only in an open month. A posted voucher is corrected by voiding it.
A voucher that pays a fund request starts APPROVED (the request was approved).
"""

from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from sqlalchemy import Select, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import church_today
from app.core.errors import business_rule, conflict, forbidden, not_found
from app.core.numbers import next_number
from app.core.security import utcnow
from app.modules.departments.models import Department
from app.modules.expenditure.balances import fund_balance
from app.modules.expenditure.models import (
    FundRequest,
    PaymentVoucher,
    RequestStatus,
    VoucherStatus,
)
from app.modules.expenditure.schemas import (
    DepartmentTotal,
    ExpenditureRegister,
    Payment,
    VoucherAction,
    VoucherCreate,
    VoucherOut,
)
from app.modules.finance_config.models import BankAccount, FundAccount, FundType
from app.modules.periods.guard import ensure_open
from app.modules.users.models import User
from app.modules.users.repository import Principal

ZERO = Decimal("0.00")
READERS = ("vouchers.write", "vouchers.approve", "vouchers.post", "reports.financial")
MAX_RANGE_DAYS = 366


# --- Who sees what ---------------------------------------------------------------------


def visible(query: Select[PaymentVoucher], principal: Principal) -> Select[PaymentVoucher]:
    """Voucher handlers see all; a department-limited finance reader their departments."""
    if any(principal.has(p) for p in READERS[:3]):
        return query
    scope = principal.department_scope("reports.financial")
    if scope is None:
        return query
    return query.where(PaymentVoucher.department_id.in_(scope))


async def require_voucher(
    session: AsyncSession, voucher_id: int, principal: Principal, *, lock: bool = False
) -> PaymentVoucher:
    query = visible(select(PaymentVoucher).where(PaymentVoucher.id == voucher_id), principal)
    if lock:
        query = query.with_for_update()
    voucher = (await session.execute(query)).scalar_one_or_none()
    if voucher is None:
        raise not_found("VOUCHER_NOT_FOUND", "Payment voucher not found")
    return voucher


async def _request_of(session: AsyncSession, voucher: PaymentVoucher) -> FundRequest | None:
    if voucher.fund_request_id is None:
        return None
    return await session.get(FundRequest, voucher.fund_request_id)


def allowed(
    principal: Principal, voucher: PaymentVoucher, request: FundRequest | None
) -> list[VoucherAction]:
    out: list[VoucherAction] = []
    if (
        voucher.status == VoucherStatus.DRAFT
        and principal.has("vouchers.approve")
        and voucher.prepared_by != principal.user_id
    ):
        out.append("approve")
    if voucher.status == VoucherStatus.APPROVED and principal.has("vouchers.post"):
        out.append("post")
    received = request is not None and request.status in (
        RequestStatus.RECEIVED,
        RequestStatus.RETIRED,
    )
    if voucher.status != VoucherStatus.VOID and principal.has("vouchers.post") and not received:
        out.append("void")
    return out


# --- Output ----------------------------------------------------------------------------


async def outs(
    session: AsyncSession, vouchers: Sequence[PaymentVoucher], principal: Principal
) -> list[VoucherOut]:
    if not vouchers:
        return []
    departments = {
        d.id: d
        for d in (
            await session.execute(
                select(Department).where(Department.id.in_({v.department_id for v in vouchers}))
            )
        ).scalars()
    }
    funds = {
        f.id: f
        for f in (
            await session.execute(
                select(FundAccount).where(FundAccount.id.in_({v.fund_account_id for v in vouchers}))
            )
        ).scalars()
    }
    banks = {
        b.id: b.name
        for b in (
            await session.execute(
                select(BankAccount).where(
                    BankAccount.id.in_({v.bank_account_id for v in vouchers if v.bank_account_id})
                )
            )
        ).scalars()
    }
    fund_requests = {
        r.id: r
        for r in (
            await session.execute(
                select(FundRequest).where(
                    FundRequest.id.in_({v.fund_request_id for v in vouchers if v.fund_request_id})
                )
            )
        ).scalars()
    }
    user_ids = {
        i
        for v in vouchers
        for i in (v.prepared_by, v.approved_by, v.posted_by, v.voided_by)
        if i is not None
    }
    names = dict(
        (await session.execute(select(User.id, User.full_name).where(User.id.in_(user_ids)))).all()
    )
    out = []
    for v in vouchers:
        request = fund_requests.get(v.fund_request_id) if v.fund_request_id else None
        out.append(
            VoucherOut(
                id=v.id,
                pv_no=v.pv_no,
                pv_date=v.pv_date,
                department_id=v.department_id,
                department_name_sw=departments[v.department_id].name_sw,
                department_name_en=departments[v.department_id].name_en,
                fund_account_id=v.fund_account_id,
                fund_name_sw=funds[v.fund_account_id].name_sw,
                fund_name_en=funds[v.fund_account_id].name_en,
                fund_request_id=v.fund_request_id,
                request_no=request.request_no if request else None,
                payee=v.payee,
                description=v.description,
                amount=v.amount,
                payment_method=v.payment_method,
                payment_ref=v.payment_ref,
                bank_account_id=v.bank_account_id,
                bank_account_name=banks.get(v.bank_account_id) if v.bank_account_id else None,
                status=v.status,
                prepared_by_name=names.get(v.prepared_by, ""),
                approved_by_name=names.get(v.approved_by) if v.approved_by else None,
                approved_at=v.approved_at,
                posted_by_name=names.get(v.posted_by) if v.posted_by else None,
                posted_at=v.posted_at,
                void_reason=v.void_reason,
                voided_by_name=names.get(v.voided_by) if v.voided_by else None,
                voided_at=v.voided_at,
                created_at=v.created_at,
                allowed=allowed(principal, v, request),
            )
        )
    return out


async def out(session: AsyncSession, voucher: PaymentVoucher, principal: Principal) -> VoucherOut:
    await session.refresh(voucher)
    (result,) = await outs(session, [voucher], principal)
    return result


# --- Checks ----------------------------------------------------------------------------


async def check_payment(session: AsyncSession, body: Payment) -> None:
    """BRL-06: paid from an active local fund (and a local bank account, if any)."""
    if body.pv_date > church_today():
        raise business_rule("PV_DATE_IN_FUTURE", "The voucher date cannot be in the future")
    fund = await session.get(FundAccount, body.fund_account_id)
    if fund is None or not fund.is_active:
        raise business_rule("FUND_INACTIVE", "Choose an active fund account")
    if fund.fund_type != FundType.LOCAL:
        raise business_rule(
            "FUND_NOT_LOCAL", "Payments come from local funds; trust funds go to the Conference"
        )
    if body.bank_account_id is not None:
        bank = await session.get(BankAccount, body.bank_account_id)
        if bank is None or not bank.is_active:
            raise business_rule("BANK_ACCOUNT_INACTIVE", "Choose an active bank account")
        if bank.fund_type != FundType.LOCAL:
            raise business_rule("BANK_ACCOUNT_NOT_LOCAL", "Pay from a local church account")
    await ensure_open(session, body.pv_date)


async def check_balance(session: AsyncSession, fund_account_id: int, amount: Decimal) -> None:
    """The fund must hold the amount. Locking the fund makes two payments wait in turn."""
    await session.execute(
        select(FundAccount.id).where(FundAccount.id == fund_account_id).with_for_update()
    )
    balance = await fund_balance(session, fund_account_id)
    if balance < amount:
        raise business_rule(
            "INSUFFICIENT_FUNDS",
            "The fund does not hold enough money",
            f"Balance: {balance}",
            extra={"balance": str(balance)},
        )


async def new_number(session: AsyncSession, pv_date: date) -> str:
    year = pv_date.year
    return await next_number(session, "PAYMENT_VOUCHER", year, f"PV-{year}-")


# --- Changes ---------------------------------------------------------------------------


async def create(session: AsyncSession, body: VoucherCreate, user_id: int) -> PaymentVoucher:
    department = await session.get(Department, body.department_id)
    if department is None or not department.is_active:
        raise business_rule("DEPARTMENT_NOT_FOUND", "Choose an active department")
    await check_payment(session, body)
    voucher = PaymentVoucher(
        pv_no=await new_number(session, body.pv_date),
        pv_date=body.pv_date,
        department_id=department.id,
        fund_account_id=body.fund_account_id,
        payee=body.payee,
        description=body.description,
        amount=body.amount,
        payment_method=body.payment_method,
        payment_ref=body.payment_ref,
        bank_account_id=body.bank_account_id,
        prepared_by=user_id,
    )
    session.add(voucher)
    await session.flush()
    return voucher


async def act(
    session: AsyncSession,
    voucher: PaymentVoucher,
    principal: Principal,
    action: VoucherAction,
    reason: str | None = None,
) -> None:
    request = await _request_of(session, voucher)
    if action not in allowed(principal, voucher, request):
        if action == "approve" and voucher.prepared_by == principal.user_id:
            raise business_rule("SELF_APPROVAL_FORBIDDEN", "Someone else approves your voucher")
        if not principal.has("vouchers.approve" if action == "approve" else "vouchers.post"):
            raise forbidden()
        if action == "void" and voucher.status != VoucherStatus.VOID:
            raise conflict("VOUCHER_RECEIVED", "The money was received: it cannot be voided")
        raise conflict("VOUCHER_STATE_INVALID", "This voucher is not at that step")
    await ensure_open(session, voucher.pv_date)
    now = utcnow()
    if action == "approve":
        voucher.status = VoucherStatus.APPROVED
        voucher.approved_by = principal.user_id
        voucher.approved_at = now
    elif action == "post":
        await check_balance(session, voucher.fund_account_id, voucher.amount)
        voucher.status = VoucherStatus.POSTED
        voucher.posted_by = principal.user_id
        voucher.posted_at = now
    else:
        voucher.status = VoucherStatus.VOID
        voucher.void_reason = reason
        voucher.voided_by = principal.user_id
        voucher.voided_at = now
        if request is not None and request.status == RequestStatus.DISBURSED:
            # Imported here: the request service uses this module for its payments.
            from app.modules.expenditure.requests import undo_disbursement

            undo_disbursement(session, request, principal, voucher, reason or "")
    await session.flush()


# --- The register ----------------------------------------------------------------------


async def register(
    session: AsyncSession, principal: Principal, from_date: date, to_date: date
) -> ExpenditureRegister:
    if to_date < from_date or (to_date - from_date).days > MAX_RANGE_DAYS:
        raise business_rule("RANGE_INVALID", "Give a date range of at most one year")
    query = visible(
        select(PaymentVoucher).where(
            PaymentVoucher.status == VoucherStatus.POSTED,
            PaymentVoucher.pv_date.between(from_date, to_date),
        ),
        principal,
    )
    vouchers = list(
        (await session.execute(query.order_by(PaymentVoucher.pv_date, PaymentVoucher.id))).scalars()
    )
    rows = await outs(session, vouchers, principal)
    totals: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for v in vouchers:
        totals[v.department_id] += v.amount
    departments = (
        await session.execute(
            select(Department)
            .where(or_(Department.is_active.is_(True), Department.id.in_(totals)))
            .order_by(Department.display_order, Department.id)
        )
    ).scalars()
    return ExpenditureRegister(
        from_date=from_date,
        to_date=to_date,
        vouchers=rows,
        by_department=[
            DepartmentTotal(
                department_id=d.id, name_sw=d.name_sw, name_en=d.name_en, amount=totals[d.id]
            )
            for d in departments
            if d.id in totals
        ],
        total=sum(totals.values(), ZERO),
    )
