"""Fund balances (Database Design §4, "Fund balance").

A local fund's balance is what posted receipts put in it, less what posted payment
vouchers took out of it, plus what recipients returned unspent when accounting for a
request (BR-EXP-07). With opening balances (G10) it starts from the opening amount and
counts only what happened after their day (`finance_config.opening`).
"""

from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.church.models import ChurchProfile
from app.modules.expenditure.models import (
    FundRequest,
    PaymentVoucher,
    RequestStatus,
    VoucherStatus,
)
from app.modules.finance_config import opening
from app.modules.finance_config.models import FundAccount, FundType
from app.modules.receipts.models import (
    BatchStatus,
    CollectionBatch,
    Receipt,
    ReceiptAllocation,
    ReceiptLine,
    RecordStatus,
)

ZERO = Decimal("0.00")


async def income_by_fund(
    session: AsyncSession,
    fund_type: FundType,
    as_of: date | None = None,
    after: date | None = None,
) -> dict[int, Decimal]:
    """Posted income of each fund of a type; with as_of, of batches dated up to that day;
    with after, of batches dated after that day."""
    query = (
        select(ReceiptAllocation.fund_account_id, func.sum(ReceiptAllocation.amount))
        .join(ReceiptLine, ReceiptLine.id == ReceiptAllocation.receipt_line_id)
        .join(Receipt, Receipt.id == ReceiptLine.receipt_id)
        .join(CollectionBatch, CollectionBatch.id == Receipt.batch_id)
        .join(FundAccount, FundAccount.id == ReceiptAllocation.fund_account_id)
        .where(
            Receipt.status == RecordStatus.ACTIVE,
            CollectionBatch.status == BatchStatus.POSTED,
            FundAccount.fund_type == fund_type,
        )
        .group_by(ReceiptAllocation.fund_account_id)
    )
    if as_of is not None:
        query = query.where(CollectionBatch.week_ending_date <= as_of)
    if after is not None:
        query = query.where(CollectionBatch.week_ending_date > after)
    rows = await session.execute(query)
    return {fund_id: amount for fund_id, amount in rows.all()}


async def spent_by_fund(
    session: AsyncSession, as_of: date | None = None, after: date | None = None
) -> dict[int, Decimal]:
    """Posted vouchers less what came back unspent, by paying fund (with as_of: vouchers
    dated up to that day; with after: dated after that day)."""
    out: dict[int, Decimal] = defaultdict(lambda: ZERO)
    dated = [] if as_of is None else [PaymentVoucher.pv_date <= as_of]
    if after is not None:
        dated.append(PaymentVoucher.pv_date > after)
    paid = await session.execute(
        select(PaymentVoucher.fund_account_id, func.sum(PaymentVoucher.amount))
        .where(PaymentVoucher.status == VoucherStatus.POSTED, *dated)
        .group_by(PaymentVoucher.fund_account_id)
    )
    for fund_id, amount in paid.all():
        out[fund_id] += amount
    returned = await session.execute(
        select(PaymentVoucher.fund_account_id, func.sum(FundRequest.amount_returned))
        .join(FundRequest, FundRequest.id == PaymentVoucher.fund_request_id)
        .where(
            PaymentVoucher.status == VoucherStatus.POSTED,
            FundRequest.status == RequestStatus.RETIRED,
            FundRequest.amount_returned > 0,
            *dated,
        )
        .group_by(PaymentVoucher.fund_account_id)
    )
    for fund_id, back in returned.all():
        out[fund_id] -= back or ZERO
    return dict(out)


async def local_balances(session: AsyncSession) -> list[tuple[FundAccount, Decimal]]:
    """Every active local fund (and any inactive one holding money), in display order."""
    start = await opening.load(session)
    income = await income_by_fund(session, FundType.LOCAL, after=start.cut())
    spent = await spent_by_fund(session, after=start.cut())
    funds = (
        await session.execute(
            select(FundAccount)
            .where(FundAccount.fund_type == FundType.LOCAL)
            .order_by(FundAccount.display_order, FundAccount.id)
        )
    ).scalars()
    out = []
    for fund in funds:
        balance = start.of(fund.id) + income.get(fund.id, ZERO) - spent.get(fund.id, ZERO)
        if fund.is_active or balance:
            out.append((fund, balance))
    return out


async def fund_balance(session: AsyncSession, fund_account_id: int) -> Decimal:
    for fund, balance in await local_balances(session):
        if fund.id == fund_account_id:
            return balance
    return ZERO


async def fiscal_year_start(session: AsyncSession, today: date) -> date:
    """The first day of the financial year that contains today (church profile setting)."""
    month = await session.scalar(select(ChurchProfile.fiscal_year_start_month)) or 1
    year = today.year if today.month >= month else today.year - 1
    return date(year, month, 1)


async def department_spent(
    session: AsyncSession, department_id: int, from_date: date, to_date: date
) -> Decimal:
    """Posted vouchers of a department in a period (less returns), for the funds check."""
    paid = await session.scalar(
        select(func.coalesce(func.sum(PaymentVoucher.amount), 0)).where(
            PaymentVoucher.department_id == department_id,
            PaymentVoucher.status == VoucherStatus.POSTED,
            PaymentVoucher.pv_date.between(from_date, to_date),
        )
    )
    returned = await session.scalar(
        select(func.coalesce(func.sum(FundRequest.amount_returned), 0))
        .join(PaymentVoucher, PaymentVoucher.fund_request_id == FundRequest.id)
        .where(
            PaymentVoucher.department_id == department_id,
            PaymentVoucher.status == VoucherStatus.POSTED,
            PaymentVoucher.pv_date.between(from_date, to_date),
            FundRequest.status == RequestStatus.RETIRED,
        )
    )
    return Decimal(paid or 0) - Decimal(returned or 0)
