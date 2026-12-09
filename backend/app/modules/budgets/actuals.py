"""What actually came in and went out in a period, for budgets, the year-to-date report
and the dashboard.

Income: active receipts of POSTED batches whose Sabbath falls in the period (a batch
counts in the month of the Saturday its week ends on, as in Taarifa ya Mwezi).
Spending: POSTED vouchers dated in the period, less what recipients returned unspent when
accounting for a request (BR-EXP-07).
"""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import week_ending
from app.modules.budgets.fiscal import Month
from app.modules.expenditure.models import (
    FundRequest,
    PaymentVoucher,
    RequestStatus,
    VoucherStatus,
)
from app.modules.periods.guard import batch_month
from app.modules.receipts.models import (
    BatchStatus,
    CollectionBatch,
    Receipt,
    ReceiptAllocation,
    ReceiptLine,
    RecordStatus,
)

ZERO = Decimal("0.00")


async def income_by_month(
    session: AsyncSession, first: date, last: date
) -> dict[Month, dict[int, Decimal]]:
    """Posted income of each fund, by the month of each batch's Sabbath."""
    rows = await session.execute(
        select(
            CollectionBatch.week_ending_date,
            ReceiptAllocation.fund_account_id,
            func.sum(ReceiptAllocation.amount),
        )
        .join(ReceiptLine, ReceiptLine.id == ReceiptAllocation.receipt_line_id)
        .join(Receipt, Receipt.id == ReceiptLine.receipt_id)
        .join(CollectionBatch, CollectionBatch.id == Receipt.batch_id)
        .where(
            Receipt.status == RecordStatus.ACTIVE,
            CollectionBatch.status == BatchStatus.POSTED,
            CollectionBatch.week_ending_date.between(first - timedelta(days=6), last),
        )
        .group_by(CollectionBatch.week_ending_date, ReceiptAllocation.fund_account_id)
    )
    out: dict[Month, dict[int, Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))
    for day, fund_id, amount in rows.all():
        if first <= week_ending(day) <= last:
            out[batch_month(day)][fund_id] += amount
    return out


async def income_by_fund(session: AsyncSession, first: date, last: date) -> dict[int, Decimal]:
    out: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for funds in (await income_by_month(session, first, last)).values():
        for fund_id, amount in funds.items():
            out[fund_id] += amount
    return dict(out)


async def spent_by_month(
    session: AsyncSession, first: date, last: date
) -> dict[Month, dict[int, Decimal]]:
    """Posted vouchers less returns, by voucher month and department."""
    out: dict[Month, dict[int, Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))
    paid = await session.execute(
        select(PaymentVoucher.pv_date, PaymentVoucher.department_id, PaymentVoucher.amount).where(
            PaymentVoucher.status == VoucherStatus.POSTED,
            PaymentVoucher.pv_date.between(first, last),
        )
    )
    for day, department_id, amount in paid.all():
        out[(day.year, day.month)][department_id] += amount
    returned = await session.execute(
        select(PaymentVoucher.pv_date, PaymentVoucher.department_id, FundRequest.amount_returned)
        .join(FundRequest, FundRequest.id == PaymentVoucher.fund_request_id)
        .where(
            PaymentVoucher.status == VoucherStatus.POSTED,
            PaymentVoucher.pv_date.between(first, last),
            FundRequest.status == RequestStatus.RETIRED,
            FundRequest.amount_returned > 0,
        )
    )
    for day, department_id, back in returned.all():
        out[(day.year, day.month)][department_id] -= back or ZERO
    return out


async def spent_by_department(session: AsyncSession, first: date, last: date) -> dict[int, Decimal]:
    out: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for departments in (await spent_by_month(session, first, last)).values():
        for department_id, amount in departments.items():
            out[department_id] += amount
    return dict(out)
