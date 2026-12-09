"""Bank deposits and collected-vs-banked (BR-BNK-02, BR-BNK-03).

A deposit goes to one bank account, so it is either Conference (trust) or local money,
and covers part or all of that money from one or more batches. Only counted and checked
money is banked: the batches must be VERIFIED or POSTED. A batch cannot be banked for
more than it collected for that fund type, so a mistyped slip is caught at entry.
A wrong deposit is voided with a reason, never edited or deleted.
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import date
from decimal import Decimal

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import church_today, week_ending
from app.core.errors import business_rule, conflict, not_found
from app.core.security import utcnow
from app.modules.banking.models import BankDeposit, DepositBatch
from app.modules.banking.schemas import (
    Banking,
    BatchBanking,
    CollectedVsBanked,
    DepositBatchOut,
    DepositCreate,
    DepositOut,
    WeekBanking,
)
from app.modules.finance_config.models import BankAccount, FundType
from app.modules.periods.guard import ensure_open
from app.modules.receipts.models import BatchStatus, CollectionBatch, Receipt, RecordStatus
from app.modules.users.models import User

ZERO = Decimal("0.00")
BANKABLE = (BatchStatus.VERIFIED, BatchStatus.POSTED)
MAX_RANGE_DAYS = 366


def _banking(collected: Decimal, banked: Decimal) -> Banking:
    return Banking(collected=collected, banked=banked, difference=collected - banked)


# --- Sums ------------------------------------------------------------------------------


async def collected(
    session: AsyncSession, batch_ids: Sequence[int]
) -> dict[int, dict[FundType, Decimal]]:
    """Conference and local totals of each batch's active receipts (their stored splits)."""
    out: dict[int, dict[FundType, Decimal]] = {
        i: {FundType.CONFERENCE: ZERO, FundType.LOCAL: ZERO} for i in batch_ids
    }
    if batch_ids:
        rows = await session.execute(
            select(
                Receipt.batch_id, func.sum(Receipt.conference_total), func.sum(Receipt.local_total)
            )
            .where(Receipt.batch_id.in_(batch_ids), Receipt.status == RecordStatus.ACTIVE)
            .group_by(Receipt.batch_id)
        )
        for batch_id, conference, local in rows:
            out[batch_id] = {FundType.CONFERENCE: conference, FundType.LOCAL: local}
    return out


async def banked(
    session: AsyncSession, batch_ids: Sequence[int]
) -> dict[int, dict[FundType, Decimal]]:
    """What active deposits took from each batch, by fund type."""
    out: dict[int, dict[FundType, Decimal]] = {
        i: {FundType.CONFERENCE: ZERO, FundType.LOCAL: ZERO} for i in batch_ids
    }
    if batch_ids:
        rows = await session.execute(
            select(DepositBatch.batch_id, BankDeposit.fund_type, func.sum(DepositBatch.amount))
            .join(BankDeposit, BankDeposit.id == DepositBatch.deposit_id)
            .where(DepositBatch.batch_id.in_(batch_ids), BankDeposit.status == RecordStatus.ACTIVE)
            .group_by(DepositBatch.batch_id, BankDeposit.fund_type)
        )
        for batch_id, fund_type, amount in rows:
            out[batch_id][FundType(fund_type)] = amount
    return out


async def batch_banking(
    session: AsyncSession, batches: Sequence[CollectionBatch]
) -> list[BatchBanking]:
    ids = [b.id for b in batches]
    got, put = await collected(session, ids), await banked(session, ids)
    return [
        BatchBanking(
            batch_id=b.id,
            week_ending_date=b.week_ending_date,
            batch_type=b.batch_type,
            description=b.description,
            status=b.status,
            conference=_banking(got[b.id][FundType.CONFERENCE], put[b.id][FundType.CONFERENCE]),
            local=_banking(got[b.id][FundType.LOCAL], put[b.id][FundType.LOCAL]),
        )
        for b in batches
    ]


async def _bankable_batches(
    session: AsyncSession, *conditions: ColumnElement[bool]
) -> list[CollectionBatch]:
    rows = await session.execute(
        select(CollectionBatch)
        .where(CollectionBatch.status.in_(BANKABLE), *conditions)
        .order_by(CollectionBatch.week_ending_date, CollectionBatch.id)
    )
    return list(rows.scalars())


async def unbanked(session: AsyncSession, fund_type: FundType) -> list[BatchBanking]:
    """Checked batches with money of this fund type not yet banked (the deposit form)."""
    rows = await batch_banking(session, await _bankable_batches(session))
    return [
        r
        for r in rows
        if (r.conference if fund_type == FundType.CONFERENCE else r.local).difference > 0
    ]


async def collected_vs_banked(
    session: AsyncSession, from_date: date, to_date: date
) -> CollectedVsBanked:
    if to_date < from_date or (to_date - from_date).days > MAX_RANGE_DAYS:
        raise business_rule("RANGE_INVALID", "Give a date range of at most one year")
    batches = await _bankable_batches(
        session,
        CollectionBatch.week_ending_date >= from_date,
        CollectionBatch.week_ending_date <= to_date,
    )
    rows = await batch_banking(session, batches)
    weeks: dict[date, list[BatchBanking]] = defaultdict(list)
    for r in rows:
        weeks[week_ending(r.week_ending_date)].append(r)

    def total(items: Iterable[BatchBanking], fund_type: FundType) -> Banking:
        parts = [i.conference if fund_type == FundType.CONFERENCE else i.local for i in items]
        return _banking(
            sum((p.collected for p in parts), ZERO), sum((p.banked for p in parts), ZERO)
        )

    return CollectedVsBanked(
        from_date=from_date,
        to_date=to_date,
        batches=rows,
        weeks=[
            WeekBanking(
                week_ending_date=week,
                conference=total(items, FundType.CONFERENCE),
                local=total(items, FundType.LOCAL),
            )
            for week, items in sorted(weeks.items())
        ],
        conference=total(rows, FundType.CONFERENCE),
        local=total(rows, FundType.LOCAL),
    )


# --- Deposits --------------------------------------------------------------------------


async def require_deposit(
    session: AsyncSession, deposit_id: int, *, lock: bool = False
) -> BankDeposit:
    query = select(BankDeposit).where(BankDeposit.id == deposit_id)
    if lock:
        query = query.with_for_update()
    deposit = (await session.execute(query)).scalar_one_or_none()
    if deposit is None:
        raise not_found("DEPOSIT_NOT_FOUND", "Deposit not found")
    return deposit


async def create_deposit(session: AsyncSession, body: DepositCreate, user_id: int) -> BankDeposit:
    account = await session.get(BankAccount, body.bank_account_id)
    if account is None or not account.is_active:
        raise business_rule("BANK_ACCOUNT_INACTIVE", "Choose an active bank account")
    if body.deposit_date > church_today():
        raise business_rule("DEPOSIT_DATE_FUTURE", "The deposit date cannot be in the future")
    ids = [b.batch_id for b in body.batches]
    if len(set(ids)) != len(ids):
        raise business_rule("DEPOSIT_BATCH_REPEATED", "Each batch may appear once in a deposit")
    if sum((b.amount for b in body.batches), ZERO) != body.amount:
        raise business_rule(
            "DEPOSIT_TOTAL_MISMATCH", "The batch amounts must add up to the deposit amount"
        )
    if body.slip_no is not None:
        taken = await session.scalar(
            select(BankDeposit.id).where(
                BankDeposit.bank_account_id == account.id,
                BankDeposit.slip_no == body.slip_no,
                BankDeposit.status == RecordStatus.ACTIVE,
            )
        )
        if taken is not None:
            raise conflict("DEPOSIT_SLIP_TAKEN", "This slip number is already recorded")

    # Locking the batches makes two deposits for the same batch wait for each other,
    # so together they cannot bank more than was collected.
    locked = await session.execute(
        select(CollectionBatch)
        .where(CollectionBatch.id.in_(ids))
        .order_by(CollectionBatch.id)
        .with_for_update()
    )
    batches = {b.id: b for b in locked.scalars()}
    await ensure_open(
        session, body.deposit_date, batch_dates=[b.week_ending_date for b in batches.values()]
    )
    fund_type = account.fund_type
    got, put = await collected(session, ids), await banked(session, ids)
    for part in body.batches:
        extra = {"batch_id": part.batch_id}
        batch = batches.get(part.batch_id)
        if batch is None:
            raise business_rule("BATCH_NOT_FOUND", "Batch not found", extra=extra)
        if batch.status not in BANKABLE:
            raise business_rule(
                "DEPOSIT_BATCH_NOT_VERIFIED",
                "Only verified or posted batches can be banked",
                extra=extra,
            )
        if body.deposit_date < batch.week_ending_date:
            raise business_rule(
                "DEPOSIT_BEFORE_COLLECTION",
                "The deposit date is before the batch date",
                extra=extra,
            )
        left = got[batch.id][fund_type] - put[batch.id][fund_type]
        if part.amount > left:
            raise business_rule(
                "DEPOSIT_EXCEEDS_COLLECTED",
                "More than the batch has left to bank",
                f"Left to bank: {left}",
                extra=extra | {"left": str(left)},
            )

    deposit = BankDeposit(
        bank_account_id=account.id,
        fund_type=fund_type,
        deposit_date=body.deposit_date,
        amount=body.amount,
        slip_no=body.slip_no,
        deposited_by=body.deposited_by,
        notes=body.notes,
        created_by=user_id,
    )
    session.add(deposit)
    await session.flush()
    session.add_all(
        DepositBatch(deposit_id=deposit.id, batch_id=p.batch_id, amount=p.amount)
        for p in body.batches
    )
    await session.flush()
    await session.refresh(deposit)
    return deposit


async def void_deposit(
    session: AsyncSession, deposit: BankDeposit, user_id: int, reason: str
) -> None:
    if deposit.status == RecordStatus.VOID:
        raise conflict("DEPOSIT_ALREADY_VOID", "This deposit is already void")
    # Voiding changes what was banked for its batches' months as well as its own.
    batch_dates = await session.scalars(
        select(CollectionBatch.week_ending_date)
        .join(DepositBatch, DepositBatch.batch_id == CollectionBatch.id)
        .where(DepositBatch.deposit_id == deposit.id)
    )
    await ensure_open(session, deposit.deposit_date, batch_dates=list(batch_dates))
    deposit.status = RecordStatus.VOID
    deposit.void_reason = reason
    deposit.voided_by = user_id
    deposit.voided_at = utcnow()


async def deposit_outs(session: AsyncSession, deposits: Sequence[BankDeposit]) -> list[DepositOut]:
    if not deposits:
        return []
    ids = [d.id for d in deposits]
    accounts = {
        a.id: a
        for a in (
            await session.execute(
                select(BankAccount).where(BankAccount.id.in_({d.bank_account_id for d in deposits}))
            )
        ).scalars()
    }
    user_ids = {d.created_by for d in deposits} | {d.voided_by for d in deposits if d.voided_by}
    names = dict(
        (await session.execute(select(User.id, User.full_name).where(User.id.in_(user_ids)))).all()
    )
    parts: dict[int, list[DepositBatchOut]] = defaultdict(list)
    rows = await session.execute(
        select(DepositBatch, CollectionBatch)
        .join(CollectionBatch, CollectionBatch.id == DepositBatch.batch_id)
        .where(DepositBatch.deposit_id.in_(ids))
        .order_by(CollectionBatch.week_ending_date, CollectionBatch.id)
    )
    for link, batch in rows.all():
        parts[link.deposit_id].append(
            DepositBatchOut(
                batch_id=batch.id,
                week_ending_date=batch.week_ending_date,
                batch_type=batch.batch_type,
                description=batch.description,
                amount=link.amount,
            )
        )
    return [
        DepositOut(
            id=d.id,
            bank_account_id=d.bank_account_id,
            bank_account_name=accounts[d.bank_account_id].name,
            institution=accounts[d.bank_account_id].institution,
            fund_type=d.fund_type,
            deposit_date=d.deposit_date,
            amount=d.amount,
            slip_no=d.slip_no,
            deposited_by=d.deposited_by,
            notes=d.notes,
            status=d.status,
            void_reason=d.void_reason,
            voided_by_name=names.get(d.voided_by) if d.voided_by else None,
            voided_at=d.voided_at,
            created_by_name=names.get(d.created_by, ""),
            created_at=d.created_at,
            batches=parts[d.id],
        )
        for d in deposits
    ]
