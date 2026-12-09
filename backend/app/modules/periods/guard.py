"""The closed-month check every financial write goes through (BR-PRD-01, Database Design §6).

A record belongs to the month of its date; a collection batch to the month of the Sabbath
its week ends on (the Saturday on or after its date), as in Taarifa ya Mwezi. Kept apart
from the period service so the receipt and banking services can use it without importing
the readiness checks, which in turn read receipts and deposits.
"""

from collections.abc import Iterable
from datetime import date

from sqlalchemy import select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import week_ending
from app.core.errors import business_rule
from app.modules.periods.models import FiscalPeriod, PeriodStatus


def batch_month(batch_date: date) -> tuple[int, int]:
    sabbath = week_ending(batch_date)
    return sabbath.year, sabbath.month


async def ensure_open(session: AsyncSession, *days: date, batch_dates: Iterable[date] = ()) -> None:
    """Refuses with PERIOD_CLOSED when any of the dates falls in a closed month.

    `days` are ordinary record dates (deposits, vouchers); `batch_dates` are collection
    batch dates, which count in the month of their Sabbath. The rows are read with a
    shared lock, so a month cannot be closed while a write that checked it is running.
    """
    months = {(d.year, d.month) for d in days} | {batch_month(d) for d in batch_dates}
    if not months:
        return
    closed = (
        await session.execute(
            select(FiscalPeriod.year, FiscalPeriod.month)
            .where(
                tuple_(FiscalPeriod.year, FiscalPeriod.month).in_(sorted(months)),
                FiscalPeriod.status == PeriodStatus.CLOSED,
            )
            .order_by(FiscalPeriod.year, FiscalPeriod.month)
            .with_for_update(read=True)
        )
    ).first()
    if closed is not None:
        year, month = closed
        raise business_rule(
            "PERIOD_CLOSED",
            "This month is closed",
            f"{year}-{month:02d} is closed; ask the administrator to reopen it",
            extra={"year": year, "month": month},
        )
