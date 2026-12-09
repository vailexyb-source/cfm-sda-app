"""Closing and reopening a month (BR-PRD-01, BR-PRD-02).

The treasurer closes a month once it is over, every batch of it is posted and every posted
shilling of it is banked. A closed month accepts no new or changed batches, receipts,
deposits or vouchers: see guard.ensure_open. Only the administrator reopens one,
at the pastor's request, with the reason recorded.
"""

import calendar
from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import church_today, week_ending
from app.core.errors import business_rule, conflict
from app.core.security import utcnow
from app.modules.banking.service import banked, collected
from app.modules.expenditure.models import PaymentVoucher, VoucherStatus
from app.modules.finance_config.models import FundType
from app.modules.periods.models import FiscalPeriod, PeriodStatus
from app.modules.periods.schemas import PeriodOut, Readiness
from app.modules.receipts.models import BatchStatus, CollectionBatch
from app.modules.users.models import User

ZERO = Decimal("0.00")


def check_month(year: int, month: int) -> None:
    if not (2000 <= year <= 2100 and 1 <= month <= 12):
        raise business_rule("MONTH_INVALID", "Choose a month between 2000 and 2100")


def _last_day(year: int, month: int) -> date:
    return date(year, month, calendar.monthrange(year, month)[1])


async def month_batches(session: AsyncSession, year: int, month: int) -> list[CollectionBatch]:
    """Batches whose Sabbath falls in the month (a batch dated up to 6 days earlier can)."""
    first, last = date(year, month, 1), _last_day(year, month)
    rows = await session.execute(
        select(CollectionBatch)
        .where(
            CollectionBatch.week_ending_date >= first - timedelta(days=6),
            CollectionBatch.week_ending_date <= last,
        )
        .order_by(CollectionBatch.week_ending_date, CollectionBatch.id)
    )
    return [b for b in rows.scalars() if first <= week_ending(b.week_ending_date) <= last]


async def readiness(session: AsyncSession, year: int, month: int) -> Readiness:
    batches = await month_batches(session, year, month)
    posted = [b.id for b in batches if b.status == BatchStatus.POSTED]
    got, put = await collected(session, posted), await banked(session, posted)
    left = {
        fund: sum((got[i][fund] - put[i][fund] for i in posted), ZERO)
        for fund in (FundType.CONFERENCE, FundType.LOCAL)
    }
    ended = _last_day(year, month) < church_today()
    unposted = sum(1 for b in batches if b.status != BatchStatus.POSTED)
    vouchers = await session.scalar(
        select(func.count())
        .select_from(PaymentVoucher)
        .where(
            PaymentVoucher.pv_date.between(date(year, month, 1), _last_day(year, month)),
            PaymentVoucher.status.in_((VoucherStatus.DRAFT, VoucherStatus.APPROVED)),
        )
    )
    return Readiness(
        ended=ended,
        unposted_batches=unposted,
        unposted_vouchers=vouchers or 0,
        unbanked_conference=left[FundType.CONFERENCE],
        unbanked_local=left[FundType.LOCAL],
        ready=ended and unposted == 0 and not vouchers and not any(left.values()),
    )


async def _names(session: AsyncSession, ids: set[int | None]) -> dict[int, str]:
    wanted = {i for i in ids if i is not None}
    if not wanted:
        return {}
    rows = await session.execute(select(User.id, User.full_name).where(User.id.in_(wanted)))
    return {i: n for i, n in rows.all()}


async def period_outs(
    session: AsyncSession, year: int, months: Sequence[int] = range(1, 13)
) -> list[PeriodOut]:
    rows = await session.execute(
        select(FiscalPeriod).where(FiscalPeriod.year == year, FiscalPeriod.month.in_(months))
    )
    stored = {p.month: p for p in rows.scalars()}
    names = await _names(
        session, {i for p in stored.values() for i in (p.closed_by, p.reopened_by)}
    )
    today = church_today()
    out = []
    for month in months:
        p = stored.get(month)
        status = p.status if p else PeriodStatus.OPEN
        started = date(year, month, 1) <= today
        out.append(
            PeriodOut(
                year=year,
                month=month,
                status=status,
                closed_by_name=names.get(p.closed_by) if p and p.closed_by else None,
                closed_at=p.closed_at if p else None,
                reopened_by_name=names.get(p.reopened_by) if p and p.reopened_by else None,
                reopened_at=p.reopened_at if p else None,
                reopen_reason=p.reopen_reason if p else None,
                readiness=(
                    await readiness(session, year, month)
                    if status == PeriodStatus.OPEN and started
                    else None
                ),
            )
        )
    return out


async def _locked(session: AsyncSession, year: int, month: int) -> FiscalPeriod:
    period = (
        await session.execute(
            select(FiscalPeriod)
            .where(FiscalPeriod.year == year, FiscalPeriod.month == month)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if period is None:
        period = FiscalPeriod(year=year, month=month, status=PeriodStatus.OPEN)
        session.add(period)
        await session.flush()
    return period


async def close(session: AsyncSession, year: int, month: int, user_id: int) -> None:
    check_month(year, month)
    period = await _locked(session, year, month)
    if period.status == PeriodStatus.CLOSED:
        raise conflict("PERIOD_ALREADY_CLOSED", "This month is already closed")
    ready = await readiness(session, year, month)
    if not ready.ended:
        raise business_rule("PERIOD_NOT_ENDED", "A month can be closed only after it ends")
    if ready.unposted_batches:
        raise business_rule(
            "PERIOD_HAS_UNPOSTED",
            "Post every batch of the month first",
            extra={"unposted_batches": ready.unposted_batches},
        )
    if ready.unposted_vouchers:
        raise business_rule(
            "PERIOD_HAS_UNPOSTED_VOUCHERS",
            "Post or void every payment voucher of the month first",
            extra={"unposted_vouchers": ready.unposted_vouchers},
        )
    if ready.unbanked_conference or ready.unbanked_local:
        raise business_rule(
            "PERIOD_HAS_UNBANKED",
            "Bank all the money of the month first",
            extra={
                "unbanked_conference": str(ready.unbanked_conference),
                "unbanked_local": str(ready.unbanked_local),
            },
        )
    period.status = PeriodStatus.CLOSED
    period.closed_by = user_id
    period.closed_at = utcnow()


async def reopen(session: AsyncSession, year: int, month: int, user_id: int, reason: str) -> None:
    check_month(year, month)
    period = await _locked(session, year, month)
    if period.status != PeriodStatus.CLOSED:
        raise conflict("PERIOD_NOT_CLOSED", "This month is not closed")
    period.status = PeriodStatus.OPEN
    period.reopened_by = user_id
    period.reopened_at = utcnow()
    period.reopen_reason = reason.strip()
