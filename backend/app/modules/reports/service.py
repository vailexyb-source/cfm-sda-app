"""Taarifa ya Mwezi: the monthly report to the Conference (BR-RPT-02, System Design §3.3).

The columns are the Saturdays of the month. A batch belongs to the week ending on the
Saturday on or after its date, as in collected-vs-banked, so a midweek batch on the
last days of a month can fall in the next month's report. Only POSTED batches count;
batches of the month that are not posted yet are listed so the report is not taken as
complete by mistake.

Rows are the fund accounts (where money lands after the split), trust then local, in
their display order. Amounts are the allocations stored when the receipts were saved,
so a later change of split rules never changes a past report. Banked is what active
deposits took from that week's posted batches, for that fund type.
"""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import week_ending
from app.core.errors import business_rule
from app.core.security import utcnow
from app.modules.banking.service import banked
from app.modules.church.models import ChurchProfile
from app.modules.finance_config.models import FundAccount, FundType
from app.modules.leadership import service as leadership
from app.modules.receipts.models import (
    BatchStatus,
    CollectionBatch,
    Receipt,
    ReceiptAllocation,
    ReceiptLine,
    RecordStatus,
)
from app.modules.reports.schemas import (
    FundSection,
    MonthlyConferenceReport,
    PendingBatch,
    ReportLine,
    Signer,
)

ZERO = Decimal("0.00")
SATURDAY = 5
# Who signs Taarifa ya Mwezi (System Design §3.3): the Elder is the Head Elder.
MONTHLY_SIGNERS = [
    ("Mhazini", "TREASURER"),
    ("Mzee wa Kanisa", "HEAD_ELDER"),
    ("Mchungaji", leadership.PASTOR),
]


def month_saturdays(year: int, month: int) -> list[date]:
    first = date(year, month, 1)
    day = first + timedelta(days=(SATURDAY - first.weekday()) % 7)
    out = []
    while day.month == month:
        out.append(day)
        day += timedelta(days=7)
    return out


def _check_month(year: int, month: int) -> None:
    if not (2000 <= year <= 2100 and 1 <= month <= 12):
        raise business_rule("MONTH_INVALID", "Give a month between 2000 and 2100")


async def _allocations(
    session: AsyncSession, batch_ids: list[int]
) -> dict[int, dict[int, Decimal]]:
    """batch id → fund account id → amount, from the batch's active receipts."""
    out: dict[int, dict[int, Decimal]] = defaultdict(dict)
    if batch_ids:
        rows = await session.execute(
            select(
                Receipt.batch_id,
                ReceiptAllocation.fund_account_id,
                func.sum(ReceiptAllocation.amount),
            )
            .join(ReceiptLine, ReceiptLine.id == ReceiptAllocation.receipt_line_id)
            .join(Receipt, Receipt.id == ReceiptLine.receipt_id)
            .where(Receipt.batch_id.in_(batch_ids), Receipt.status == RecordStatus.ACTIVE)
            .group_by(Receipt.batch_id, ReceiptAllocation.fund_account_id)
        )
        for batch_id, fund_account_id, amount in rows:
            out[batch_id][fund_account_id] = amount
    return out


def _section(
    fund_type: FundType,
    accounts: list[FundAccount],
    weeks: list[date],
    collected: dict[date, dict[int, Decimal]],
    banked_by_week: dict[date, Decimal],
) -> FundSection:
    lines = []
    for account in accounts:
        amounts = [collected[w].get(account.id, ZERO) for w in weeks]
        # A closed account stays off the report unless money still landed in it.
        if not account.is_active and not any(amounts):
            continue
        lines.append(
            ReportLine(
                fund_account_id=account.id,
                code=account.code,
                name_sw=account.name_sw,
                name_en=account.name_en,
                weeks=amounts,
                total=sum(amounts, ZERO),
            )
        )
    totals = [sum((line.weeks[i] for line in lines), ZERO) for i in range(len(weeks))]
    bank = [banked_by_week[w] for w in weeks]
    return FundSection(
        fund_type=fund_type,
        lines=lines,
        collected=totals,
        collected_total=sum(totals, ZERO),
        banked=bank,
        banked_total=sum(bank, ZERO),
        difference=[c - b for c, b in zip(totals, bank, strict=True)],
        difference_total=sum(totals, ZERO) - sum(bank, ZERO),
    )


async def monthly_conference(
    session: AsyncSession, year: int, month: int
) -> MonthlyConferenceReport:
    _check_month(year, month)
    weeks = month_saturdays(year, month)
    # Every date whose Saturday falls in this month.
    batches = list(
        (
            await session.execute(
                select(CollectionBatch)
                .where(
                    CollectionBatch.week_ending_date >= weeks[0] - timedelta(days=6),
                    CollectionBatch.week_ending_date <= weeks[-1],
                )
                .order_by(CollectionBatch.week_ending_date, CollectionBatch.id)
            )
        ).scalars()
    )
    posted = [b for b in batches if b.status == BatchStatus.POSTED]
    ids = [b.id for b in posted]
    allocations = await _allocations(session, ids)
    deposits = await banked(session, ids)

    collected: dict[date, dict[int, Decimal]] = {w: defaultdict(lambda: ZERO) for w in weeks}
    bank: dict[FundType, dict[date, Decimal]] = {t: dict.fromkeys(weeks, ZERO) for t in FundType}
    for b in posted:
        week = week_ending(b.week_ending_date)
        for fund_account_id, amount in allocations[b.id].items():
            collected[week][fund_account_id] += amount
        for fund_type in FundType:
            bank[fund_type][week] += deposits[b.id][fund_type]

    used = {f for per_week in collected.values() for f in per_week}
    accounts = list(
        (
            await session.execute(
                select(FundAccount)
                .where(or_(FundAccount.is_active.is_(True), FundAccount.id.in_(used)))
                .order_by(FundAccount.display_order, FundAccount.id)
            )
        ).scalars()
    )
    sections = {
        t: _section(t, [a for a in accounts if a.fund_type == t], weeks, collected, bank[t])
        for t in FundType
    }
    trust, local = sections[FundType.CONFERENCE], sections[FundType.LOCAL]
    income = [c + loc for c, loc in zip(trust.collected, local.collected, strict=True)]

    profile = await session.get(ChurchProfile, 1)
    if profile is None:
        raise RuntimeError("church_profile row 1 is missing (seeded by migration 0004)")
    return MonthlyConferenceReport(
        year=year,
        month=month,
        church_name=profile.name,
        district_name=profile.district_name,
        conference_name=profile.conference_name,
        weeks=weeks,
        conference=trust,
        local=local,
        income=income,
        income_total=trust.collected_total + local.collected_total,
        pending_batches=[
            PendingBatch(
                batch_id=b.id,
                week_ending_date=b.week_ending_date,
                batch_type=b.batch_type,
                description=b.description,
                status=b.status,
            )
            for b in batches
            if b.status != BatchStatus.POSTED
        ],
        signers=[
            Signer(role=role, name=await leadership.signer_name(session, code))
            for role, code in MONTHLY_SIGNERS
        ],
        generated_at=utcnow(),
    )
