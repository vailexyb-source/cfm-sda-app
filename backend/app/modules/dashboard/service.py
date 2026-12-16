"""Dashboard figures. Income counts in the week and month of its batch's Sabbath, as in
the reports; spending in the month of the voucher date."""

from collections.abc import Iterable
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import church_today, week_ending
from app.modules.assets import service as assets
from app.modules.assets.models import AssetDisposal, DisposalStatus
from app.modules.budgets import actuals, fiscal
from app.modules.budgets.models import Budget, BudgetStatus
from app.modules.dashboard.schemas import (
    AssetAlerts,
    Dashboard,
    Membership,
    Money,
    MonthTotals,
    PeriodTotals,
    Todo,
)
from app.modules.expenditure import requests as fund_requests
from app.modules.expenditure.models import FundRequest, PaymentVoucher, VoucherStatus
from app.modules.finance_config.models import (
    AllocationRuleProposal,
    FundAccount,
    FundType,
    ProposalStatus,
)
from app.modules.members.models import Member, MembershipStatus
from app.modules.receipts.models import BatchStatus, CollectionBatch
from app.modules.users.repository import Principal

ZERO = Decimal("0.00")
Month = tuple[int, int]


def _shift(month: Month, by: int) -> Month:
    index = month[0] * 12 + month[1] - 1 + by
    return index // 12, index % 12 + 1


def _split(
    funds: Iterable[dict[int, Decimal]], types: dict[int, FundType]
) -> tuple[Decimal, Decimal]:
    conference = local = ZERO
    for by_fund in funds:
        for fund_id, amount in by_fund.items():
            if types.get(fund_id) == FundType.CONFERENCE:
                conference += amount
            else:
                local += amount
    return conference, local


async def money(session: AsyncSession, today: date) -> Money:
    found = await session.execute(select(FundAccount.id, FundAccount.fund_type))
    types = {fund_id: fund_type for fund_id, fund_type in found.all()}
    this = (today.year, today.month)
    first_month = await fiscal.start_month(session)
    year_months = fiscal.months_of(fiscal.year_of(today, first_month), first_month)
    oldest = min(_shift(this, -11), year_months[0])
    month_end = fiscal.last_day(this)
    income = await actuals.income_by_month(session, fiscal.first_day(oldest), month_end)
    spent = await actuals.spent_by_month(session, fiscal.first_day(oldest), month_end)

    def totals(months: list[Month]) -> tuple[Decimal, Decimal, Decimal]:
        conference, local = _split((income[m] for m in months if m in income), types)
        out = sum((sum(spent[m].values(), ZERO) for m in months if m in spent), ZERO)
        return conference, local, out

    sabbath = week_ending(today)
    week_income = await actuals.income_by_month(session, sabbath, sabbath)
    week_spent = await actuals.spent_by_month(session, sabbath - timedelta(days=6), sabbath)
    w_conf, w_local = _split(week_income.values(), types)
    periods = [
        PeriodTotals(
            period="week",
            first=sabbath - timedelta(days=6),
            last=sabbath,
            conference=w_conf,
            local=w_local,
            spent=sum((sum(x.values(), ZERO) for x in week_spent.values()), ZERO),
        )
    ]
    elapsed = year_months[: year_months.index(this) + 1]
    for name, months, first in (
        ("month", [this], fiscal.first_day(this)),
        ("year", elapsed, fiscal.first_day(year_months[0])),
    ):
        conference, local, out = totals(months)
        periods.append(
            PeriodTotals(
                period=name,
                first=first,
                last=month_end,
                conference=conference,
                local=local,
                spent=out,
            )
        )
    trend = []
    for i in range(-11, 1):
        m = _shift(this, i)
        conference, local, out = totals([m])
        trend.append(
            MonthTotals(year=m[0], month=m[1], conference=conference, local=local, spent=out)
        )
    return Money(periods=periods, trend=trend)


async def _count(session: AsyncSession, query: object) -> int:
    return int(await session.scalar(query) or 0)  # type: ignore[call-overload]


async def todo(session: AsyncSession, me: Principal) -> list[Todo]:
    """What is waiting for this user, by the permissions they hold; others' work only
    (nobody verifies, approves or decides their own)."""
    out: list[Todo] = []
    uid = me.user_id
    if any(me.has(p) for p in fund_requests.READERS):
        candidates = (
            await session.execute(
                fund_requests.visible(select(FundRequest), me).where(
                    FundRequest.status.in_(fund_requests.OPEN)
                )
            )
        ).scalars()
        waiting = await fund_requests.awaiting(session, me, list(candidates))
        out.append(Todo(key="requests", count=len(waiting)))
    vouchers = select(func.count()).select_from(PaymentVoucher)
    if me.has("vouchers.approve"):
        n = await _count(
            session,
            vouchers.where(
                PaymentVoucher.status == VoucherStatus.DRAFT, PaymentVoucher.prepared_by != uid
            ),
        )
        out.append(Todo(key="vouchers_approve", count=n))
    if me.has("vouchers.post"):
        n = await _count(session, vouchers.where(PaymentVoucher.status == VoucherStatus.APPROVED))
        out.append(Todo(key="vouchers_post", count=n))
    batches = select(func.count()).select_from(CollectionBatch)
    if me.has("receipts.verify"):
        n = await _count(
            session,
            batches.where(
                CollectionBatch.status == BatchStatus.SUBMITTED,
                CollectionBatch.prepared_by != uid,
            ),
        )
        out.append(Todo(key="batches_verify", count=n))
    if me.has("receipts.post"):
        n = await _count(session, batches.where(CollectionBatch.status == BatchStatus.VERIFIED))
        out.append(Todo(key="batches_post", count=n))
    if me.has("finance.config_approve"):
        n = await _count(
            session,
            select(func.count())
            .select_from(AllocationRuleProposal)
            .where(
                AllocationRuleProposal.status == ProposalStatus.PENDING,
                AllocationRuleProposal.proposed_by != uid,
            ),
        )
        out.append(Todo(key="split_proposals", count=n))
    if me.has("budgets.approve"):
        n = await _count(
            session,
            select(func.count())
            .select_from(Budget)
            .where(Budget.status == BudgetStatus.DRAFT, Budget.created_by != uid),
        )
        out.append(Todo(key="budgets_approve", count=n))
    disposals = select(func.count()).select_from(AssetDisposal)
    if me.has(assets.APPROVE):
        n = await _count(
            session,
            disposals.where(
                AssetDisposal.status == DisposalStatus.REQUESTED,
                AssetDisposal.requested_by != uid,
            ),
        )
        out.append(Todo(key="disposals_approve", count=n))
    if me.has(assets.MANAGE):
        n = await _count(session, disposals.where(AssetDisposal.status == DisposalStatus.APPROVED))
        out.append(Todo(key="disposals_complete", count=n))
    return out


async def asset_alerts(session: AsyncSession, me: Principal, today: date) -> AssetAlerts:
    days = await assets.alert_days(session)
    found = await assets.register(session, me, assets.AssetFilter(expiring_within_days=days), today)
    soonest = sorted(found.items, key=lambda a: (a.expiry_date, a.asset_tag))
    expired = sum(1 for a in soonest if (a.expires_in_days or 0) < 0)
    return AssetAlerts(
        alert_days=days,
        expired=expired,
        expiring=len(soonest) - expired,
        items=soonest[:10],
    )


async def membership(session: AsyncSession) -> Membership:
    found = await session.execute(
        select(Member.membership_status, func.count())
        .where(Member.deleted_at.is_(None))
        .group_by(Member.membership_status)
    )
    rows = {status: count for status, count in found.all()}
    return Membership(
        active=int(rows.get(MembershipStatus.ACTIVE, 0)),
        non_members=int(rows.get(MembershipStatus.NON_MEMBER, 0)),
    )


def _unscoped(me: Principal, permission: str) -> bool:
    return me.has(permission) and me.department_scope(permission) is None


async def dashboard(session: AsyncSession, me: Principal) -> Dashboard:
    today = church_today()
    whole_church = _unscoped(me, "reports.financial")
    return Dashboard(
        today=today,
        money=await money(session, today) if whole_church else None,
        todo=await todo(session, me),
        membership=await membership(session) if _unscoped(me, "members.read") else None,
        asset_alerts=await asset_alerts(session, me, today) if me.has(assets.READ) else None,
    )
