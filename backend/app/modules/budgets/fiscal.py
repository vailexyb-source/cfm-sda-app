"""Fiscal years (church profile: the month a year starts). A fiscal year is named by the
calendar year it starts in: with a July start, 2026 runs July 2026 to June 2027."""

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.church.models import ChurchProfile

Month = tuple[int, int]


async def start_month(session: AsyncSession) -> int:
    return await session.scalar(select(ChurchProfile.fiscal_year_start_month)) or 1


def year_of(day: date, first_month: int) -> int:
    return day.year if day.month >= first_month else day.year - 1


def months_of(fiscal_year: int, first_month: int) -> list[Month]:
    """The 12 (year, month) pairs of a fiscal year, in order."""
    out = []
    year, month = fiscal_year, first_month
    for _ in range(12):
        out.append((year, month))
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return out


def first_day(month: Month) -> date:
    return date(month[0], month[1], 1)


def last_day(month: Month) -> date:
    year, m = month
    return (date(year + 1, 1, 1) if m == 12 else date(year, m + 1, 1)) - timedelta(days=1)
