"""Conference remittances and what is still owed (BR-BNK-04, BR-RPT-07, BRL-06).

Trust money leaves the church only through a remittance. A month owes the Conference what
its posted batches put in each trust fund, a batch counting in the month of its Sabbath
as in Taarifa ya Mwezi. A remittance names the month it pays for and how much of each
trust fund it carries, never more than that month still owes for the fund. A wrong one
is voided with a reason, never edited or deleted.
"""

from collections import defaultdict
from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import ColumnElement, Select, func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import church_today, week_ending
from app.core.errors import business_rule, conflict, not_found
from app.core.security import utcnow
from app.modules.banking.models import ConferenceRemittance, RemittanceLine
from app.modules.banking.schemas import (
    FundOwed,
    MonthOwed,
    Outstanding,
    RemittanceCreate,
    RemittanceLineOut,
    RemittanceOut,
    RemittanceStatement,
)
from app.modules.finance_config import opening
from app.modules.finance_config.models import BankAccount, FundAccount, FundType
from app.modules.periods.guard import batch_month, ensure_open
from app.modules.receipts.models import (
    BatchStatus,
    CollectionBatch,
    Receipt,
    ReceiptAllocation,
    ReceiptLine,
    RecordStatus,
)
from app.modules.users.models import User

ZERO = Decimal("0.00")
Month = tuple[int, int]
ByFund = dict[int, Decimal]


# --- Sums ------------------------------------------------------------------------------


def _trust_income(*where: ColumnElement[bool]) -> Select[date, int, Decimal]:
    return (
        select(
            CollectionBatch.week_ending_date,
            ReceiptAllocation.fund_account_id,
            func.sum(ReceiptAllocation.amount),
        )
        .join(ReceiptLine, ReceiptLine.id == ReceiptAllocation.receipt_line_id)
        .join(Receipt, Receipt.id == ReceiptLine.receipt_id)
        .join(CollectionBatch, CollectionBatch.id == Receipt.batch_id)
        .join(FundAccount, FundAccount.id == ReceiptAllocation.fund_account_id)
        .where(
            Receipt.status == RecordStatus.ACTIVE,
            CollectionBatch.status == BatchStatus.POSTED,
            FundAccount.fund_type == FundType.CONFERENCE,
            *where,
        )
        .group_by(CollectionBatch.week_ending_date, ReceiptAllocation.fund_account_id)
    )


def _after_opening(start: opening.Opening) -> list[ColumnElement[bool]]:
    cut = start.cut()
    return [] if cut is None else [CollectionBatch.week_ending_date > cut]


def _opening_owed(start: opening.Opening) -> ByFund:
    return {
        fund_id: amount
        for fund_id, amount in start.amounts.items()
        if start.types[fund_id] == FundType.CONFERENCE and amount
    }


async def owed_by_month(session: AsyncSession, first: date, last: date) -> dict[Month, ByFund]:
    """Posted trust income of the batches whose Sabbath falls from first to last.

    With opening balances (G10), what was still owed on their day is owed in that day's
    month, and only batches dated after the day count.
    """
    start = await opening.load(session)
    rows = await session.execute(
        _trust_income(
            CollectionBatch.week_ending_date.between(first - timedelta(days=6), last),
            *_after_opening(start),
        )
    )
    out: dict[Month, ByFund] = defaultdict(lambda: defaultdict(lambda: ZERO))
    for day, fund_id, amount in rows.all():
        if first <= week_ending(day) <= last:
            out[batch_month(day)][fund_id] += amount
    if start.as_of is not None and first <= start.as_of <= last:
        for fund_id, amount in _opening_owed(start).items():
            out[(start.as_of.year, start.as_of.month)][fund_id] += amount
    return out


async def owed_before(session: AsyncSession, first: date) -> ByFund:
    """Posted trust income of every batch whose Sabbath falls before the day (with the
    opening amounts owed, when their day is before it)."""
    start = await opening.load(session)
    last_sabbath = week_ending(first) - timedelta(days=7)
    rows = await session.execute(
        _trust_income(CollectionBatch.week_ending_date <= last_sabbath, *_after_opening(start))
    )
    out: ByFund = defaultdict(lambda: ZERO)
    for _day, fund_id, amount in rows.all():
        out[fund_id] += amount
    if start.as_of is not None and start.as_of < first:
        for fund_id, amount in _opening_owed(start).items():
            out[fund_id] += amount
    return out


def _remitted_query(*where: ColumnElement[bool]) -> Select[int, int, int, Decimal]:
    return (
        select(
            ConferenceRemittance.period_year,
            ConferenceRemittance.period_month,
            RemittanceLine.fund_account_id,
            func.sum(RemittanceLine.amount),
        )
        .join(ConferenceRemittance, ConferenceRemittance.id == RemittanceLine.remittance_id)
        .where(ConferenceRemittance.status == RecordStatus.ACTIVE, *where)
        .group_by(
            ConferenceRemittance.period_year,
            ConferenceRemittance.period_month,
            RemittanceLine.fund_account_id,
        )
    )


async def remitted_by_month(
    session: AsyncSession, first: Month, last: Month
) -> dict[Month, ByFund]:
    period = tuple_(ConferenceRemittance.period_year, ConferenceRemittance.period_month)
    rows = await session.execute(_remitted_query(period >= tuple_(*first), period <= tuple_(*last)))
    out: dict[Month, ByFund] = defaultdict(lambda: defaultdict(lambda: ZERO))
    for year, month, fund_id, amount in rows.all():
        out[(year, month)][fund_id] += amount
    return out


async def remitted_before(session: AsyncSession, first: Month) -> ByFund:
    period = tuple_(ConferenceRemittance.period_year, ConferenceRemittance.period_month)
    rows = await session.execute(_remitted_query(period < tuple_(*first)))
    out: ByFund = defaultdict(lambda: ZERO)
    for _year, _month, fund_id, amount in rows.all():
        out[fund_id] += amount
    return out


async def remitted_until(session: AsyncSession, as_of: date, after: date | None = None) -> Decimal:
    """Every active remittance sent on or before the day (for the trust book balance);
    with after, only those sent after that day."""
    since = [] if after is None else [ConferenceRemittance.remittance_date > after]
    total = await session.scalar(
        select(func.coalesce(func.sum(ConferenceRemittance.total_amount), 0)).where(
            ConferenceRemittance.status == RecordStatus.ACTIVE,
            ConferenceRemittance.remittance_date <= as_of,
            *since,
        )
    )
    return Decimal(total or 0)


async def _trust_funds(session: AsyncSession, used: set[int]) -> list[FundAccount]:
    """Active trust funds, and inactive ones that appear in the figures."""
    funds = (
        await session.execute(
            select(FundAccount)
            .where(FundAccount.fund_type == FundType.CONFERENCE)
            .order_by(FundAccount.display_order, FundAccount.id)
        )
    ).scalars()
    return [f for f in funds if f.is_active or f.id in used]


def _fund_owed(fund: FundAccount, owed: Decimal, remitted: Decimal) -> FundOwed:
    return FundOwed(
        fund_account_id=fund.id,
        code=fund.code,
        name_sw=fund.name_sw,
        name_en=fund.name_en,
        owed=owed,
        remitted=remitted,
        outstanding=owed - remitted,
    )


def _last_day(year: int, month: int) -> date:
    return (date(year + month // 12, month % 12 + 1, 1)) - timedelta(days=1)


def _outstanding_of(owed: ByFund, remitted: ByFund) -> Decimal:
    return sum((owed.get(f, ZERO) - remitted.get(f, ZERO) for f in set(owed) | set(remitted)), ZERO)


async def outstanding(session: AsyncSession, year: int, month: int) -> Outstanding:
    first = date(year, month, 1)
    owed = (await owed_by_month(session, first, _last_day(year, month)))[(year, month)]
    remitted = (await remitted_by_month(session, (year, month), (year, month)))[(year, month)]
    earlier = _outstanding_of(
        await owed_before(session, first), await remitted_before(session, (year, month))
    )
    funds = [
        _fund_owed(f, owed.get(f.id, ZERO), remitted.get(f.id, ZERO))
        for f in await _trust_funds(session, set(owed) | set(remitted))
    ]
    total_owed = sum((f.owed for f in funds), ZERO)
    total_remitted = sum((f.remitted for f in funds), ZERO)
    return Outstanding(
        year=year,
        month=month,
        funds=funds,
        owed=total_owed,
        remitted=total_remitted,
        outstanding=total_owed - total_remitted,
        earlier_outstanding=earlier,
    )


async def statement(session: AsyncSession, year: int) -> RemittanceStatement:
    """BR-RPT-07: owed vs remitted for each month and each trust fund of a year."""
    first = date(year, 1, 1)
    owed = await owed_by_month(session, first, date(year, 12, 31))
    remitted = await remitted_by_month(session, (year, 1), (year, 12))
    months = []
    by_fund_owed: ByFund = defaultdict(lambda: ZERO)
    by_fund_remitted: ByFund = defaultdict(lambda: ZERO)
    for month in range(1, 13):
        o, r = owed.get((year, month), {}), remitted.get((year, month), {})
        for fund_id, amount in o.items():
            by_fund_owed[fund_id] += amount
        for fund_id, amount in r.items():
            by_fund_remitted[fund_id] += amount
        o_total, r_total = sum(o.values(), ZERO), sum(r.values(), ZERO)
        months.append(
            MonthOwed(month=month, owed=o_total, remitted=r_total, outstanding=o_total - r_total)
        )
    funds = [
        _fund_owed(f, by_fund_owed.get(f.id, ZERO), by_fund_remitted.get(f.id, ZERO))
        for f in await _trust_funds(session, set(by_fund_owed) | set(by_fund_remitted))
    ]
    remittances = (
        await session.execute(
            select(ConferenceRemittance)
            .where(ConferenceRemittance.period_year == year)
            .order_by(
                ConferenceRemittance.period_month,
                ConferenceRemittance.remittance_date,
                ConferenceRemittance.id,
            )
        )
    ).scalars()
    total_owed = sum((m.owed for m in months), ZERO)
    total_remitted = sum((m.remitted for m in months), ZERO)
    return RemittanceStatement(
        year=year,
        months=months,
        funds=funds,
        owed=total_owed,
        remitted=total_remitted,
        outstanding=total_owed - total_remitted,
        earlier_outstanding=_outstanding_of(
            await owed_before(session, first), await remitted_before(session, (year, 1))
        ),
        remittances=await outs(session, list(remittances)),
    )


# --- Changes ---------------------------------------------------------------------------


async def require_remittance(
    session: AsyncSession, remittance_id: int, *, lock: bool = False
) -> ConferenceRemittance:
    query = select(ConferenceRemittance).where(ConferenceRemittance.id == remittance_id)
    if lock:
        query = query.with_for_update()
    remittance = (await session.execute(query)).scalar_one_or_none()
    if remittance is None:
        raise not_found("REMITTANCE_NOT_FOUND", "Remittance not found")
    return remittance


async def create(
    session: AsyncSession, body: RemittanceCreate, user_id: int
) -> ConferenceRemittance:
    today = church_today()
    first = date(body.period_year, body.period_month, 1)
    if first > today:
        raise business_rule("PERIOD_IN_FUTURE", "That month has not started yet")
    if body.remittance_date > today:
        raise business_rule("REMITTANCE_DATE_FUTURE", "The remittance date cannot be in the future")
    if body.remittance_date < first:
        raise business_rule(
            "REMITTANCE_BEFORE_PERIOD", "A month's money is sent once the month has started"
        )
    if body.bank_account_id is not None:
        account = await session.get(BankAccount, body.bank_account_id)
        if account is None or not account.is_active:
            raise business_rule("BANK_ACCOUNT_INACTIVE", "Choose an active bank account")
        if account.fund_type != FundType.CONFERENCE:
            raise business_rule(
                "BANK_ACCOUNT_NOT_CONFERENCE", "Trust money is sent from the trust account"
            )
    fund_ids = [line.fund_account_id for line in body.lines]
    if len(set(fund_ids)) != len(fund_ids):
        raise business_rule("REMITTANCE_FUND_REPEATED", "Each fund may appear only once")
    if sum((line.amount for line in body.lines), ZERO) != body.total_amount:
        raise business_rule(
            "REMITTANCE_TOTAL_MISMATCH", "The fund amounts must add up to the total"
        )
    # Locking the funds makes two remittances for them wait in turn.
    funds = {
        f.id: f
        for f in (
            await session.execute(
                select(FundAccount)
                .where(FundAccount.id.in_(fund_ids))
                .order_by(FundAccount.id)
                .with_for_update()
            )
        ).scalars()
    }
    for fund_id in fund_ids:
        fund = funds.get(fund_id)
        if fund is None or fund.fund_type != FundType.CONFERENCE:
            raise business_rule(
                "FUND_NOT_CONFERENCE",
                "Only trust (Conference) funds are remitted",
                extra={"fund_account_id": fund_id},
            )
    await ensure_open(session, body.remittance_date)
    still = {
        f.fund_account_id: f.outstanding
        for f in (await outstanding(session, body.period_year, body.period_month)).funds
    }
    for line in body.lines:
        left = still.get(line.fund_account_id, ZERO)
        if line.amount > left:
            raise business_rule(
                "REMITTANCE_EXCEEDS_OWED",
                "More than the month still owes for this fund",
                f"{funds[line.fund_account_id].code}: {left}",
                extra={"fund_account_id": line.fund_account_id, "outstanding": str(left)},
            )
    remittance = ConferenceRemittance(
        period_year=body.period_year,
        period_month=body.period_month,
        remittance_date=body.remittance_date,
        reference=body.reference,
        bank_account_id=body.bank_account_id,
        total_amount=body.total_amount,
        notes=body.notes,
        created_by=user_id,
    )
    session.add(remittance)
    await session.flush()
    session.add_all(
        RemittanceLine(
            remittance_id=remittance.id, fund_account_id=line.fund_account_id, amount=line.amount
        )
        for line in body.lines
    )
    await session.flush()
    await session.refresh(remittance)
    return remittance


async def void(
    session: AsyncSession, remittance: ConferenceRemittance, user_id: int, reason: str
) -> None:
    if remittance.status == RecordStatus.VOID:
        raise conflict("REMITTANCE_ALREADY_VOID", "This remittance is already void")
    await ensure_open(session, remittance.remittance_date)
    remittance.status = RecordStatus.VOID
    remittance.void_reason = reason
    remittance.voided_by = user_id
    remittance.voided_at = utcnow()
    await session.flush()


# --- Output ----------------------------------------------------------------------------


async def outs(
    session: AsyncSession, remittances: Sequence[ConferenceRemittance]
) -> list[RemittanceOut]:
    if not remittances:
        return []
    ids = [r.id for r in remittances]
    accounts = dict(
        (
            await session.execute(
                select(BankAccount.id, BankAccount.name).where(
                    BankAccount.id.in_(
                        {r.bank_account_id for r in remittances if r.bank_account_id}
                    )
                )
            )
        ).all()
    )
    user_ids = {r.created_by for r in remittances} | {
        r.voided_by for r in remittances if r.voided_by
    }
    names = dict(
        (await session.execute(select(User.id, User.full_name).where(User.id.in_(user_ids)))).all()
    )
    lines: dict[int, list[RemittanceLineOut]] = defaultdict(list)
    rows = await session.execute(
        select(RemittanceLine, FundAccount)
        .join(FundAccount, FundAccount.id == RemittanceLine.fund_account_id)
        .where(RemittanceLine.remittance_id.in_(ids))
        .order_by(FundAccount.display_order, FundAccount.id)
    )
    for line, fund in rows.all():
        lines[line.remittance_id].append(
            RemittanceLineOut(
                fund_account_id=fund.id,
                code=fund.code,
                name_sw=fund.name_sw,
                name_en=fund.name_en,
                amount=line.amount,
            )
        )
    return [
        RemittanceOut(
            id=r.id,
            period_year=r.period_year,
            period_month=r.period_month,
            remittance_date=r.remittance_date,
            reference=r.reference,
            bank_account_id=r.bank_account_id,
            bank_account_name=accounts.get(r.bank_account_id) if r.bank_account_id else None,
            total_amount=r.total_amount,
            status=r.status,
            notes=r.notes,
            void_reason=r.void_reason,
            voided_by_name=names.get(r.voided_by) if r.voided_by else None,
            voided_at=r.voided_at,
            created_by_name=names.get(r.created_by, ""),
            created_at=r.created_at,
            lines=lines[r.id],
        )
        for r in remittances
    ]
