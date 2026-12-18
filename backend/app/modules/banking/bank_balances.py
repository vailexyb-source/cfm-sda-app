"""Salio Halisi Benki: recorded bank balances against the books (BR-BNK-05).

The treasurer records each account's balance from its statement, usually at month end.
The comparison takes, for each active account, its latest balance on or before a day and
sets the total of each fund type against the book balance on that day:

- trust: posted trust income (batches dated up to the day) less remittances sent;
- local: the local fund balances (posted income less posted payments plus returns).

The books also hold cash not yet banked, so a difference is a prompt to look, not an error.
"""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import church_today
from app.core.errors import business_rule
from app.modules.banking.models import BankBalanceSnapshot
from app.modules.banking.remittances import remitted_until
from app.modules.banking.schemas import (
    AccountBalance,
    BalanceOut,
    BalanceRecord,
    Reconciliation,
    Reconciliations,
)
from app.modules.expenditure.balances import income_by_fund, spent_by_fund
from app.modules.finance_config import opening
from app.modules.finance_config.models import BankAccount, FundType
from app.modules.periods.guard import ensure_open
from app.modules.users.models import User

ZERO = Decimal("0.00")


async def record(
    session: AsyncSession, body: BalanceRecord, user_id: int
) -> tuple[BankBalanceSnapshot, dict[str, str] | None]:
    """Records the balance, replacing one already recorded for that account and day.

    Returns the snapshot and, when it replaced one, the old values for the audit log.
    """
    account = await session.get(BankAccount, body.bank_account_id)
    if account is None or not account.is_active:
        raise business_rule("BANK_ACCOUNT_INACTIVE", "Choose an active bank account")
    if body.as_of_date > church_today():
        raise business_rule("BALANCE_DATE_FUTURE", "The balance date cannot be in the future")
    await ensure_open(session, body.as_of_date)
    snapshot = (
        await session.execute(
            select(BankBalanceSnapshot)
            .where(
                BankBalanceSnapshot.bank_account_id == body.bank_account_id,
                BankBalanceSnapshot.as_of_date == body.as_of_date,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    before = None
    if snapshot is None:
        snapshot = BankBalanceSnapshot(
            bank_account_id=body.bank_account_id, as_of_date=body.as_of_date
        )
        session.add(snapshot)
    else:
        before = {"balance": str(snapshot.balance), "statement_ref": snapshot.statement_ref or ""}
    snapshot.balance = body.balance
    snapshot.statement_ref = body.statement_ref
    snapshot.created_by = user_id
    await session.flush()
    await session.refresh(snapshot)
    return snapshot, before


async def outs(session: AsyncSession, snapshots: Sequence[BankBalanceSnapshot]) -> list[BalanceOut]:
    if not snapshots:
        return []
    accounts = {
        a.id: a
        for a in (
            await session.execute(
                select(BankAccount).where(
                    BankAccount.id.in_({s.bank_account_id for s in snapshots})
                )
            )
        ).scalars()
    }
    names = dict(
        (
            await session.execute(
                select(User.id, User.full_name).where(
                    User.id.in_({s.created_by for s in snapshots})
                )
            )
        ).all()
    )
    return [
        BalanceOut(
            id=s.id,
            bank_account_id=s.bank_account_id,
            bank_account_name=accounts[s.bank_account_id].name,
            institution=accounts[s.bank_account_id].institution,
            fund_type=accounts[s.bank_account_id].fund_type,
            as_of_date=s.as_of_date,
            balance=s.balance,
            statement_ref=s.statement_ref,
            created_by_name=names.get(s.created_by, ""),
            created_at=s.created_at,
        )
        for s in snapshots
    ]


async def latest_balances(session: AsyncSession, as_of: date) -> dict[int, BankBalanceSnapshot]:
    """Each account's latest recorded balance on or before the day."""
    latest = (
        select(
            BankBalanceSnapshot.bank_account_id,
            func.max(BankBalanceSnapshot.as_of_date).label("day"),
        )
        .where(BankBalanceSnapshot.as_of_date <= as_of)
        .group_by(BankBalanceSnapshot.bank_account_id)
        .subquery()
    )
    rows = await session.execute(
        select(BankBalanceSnapshot).join(
            latest,
            (latest.c.bank_account_id == BankBalanceSnapshot.bank_account_id)
            & (latest.c.day == BankBalanceSnapshot.as_of_date),
        )
    )
    return {s.bank_account_id: s for s in rows.scalars()}


async def reconciliation(session: AsyncSession, as_of: date) -> Reconciliations:
    latest = await latest_balances(session, as_of)
    accounts = (
        await session.execute(
            select(BankAccount)
            .where(BankAccount.is_active.is_(True))
            .order_by(BankAccount.fund_type, BankAccount.name)
        )
    ).scalars()
    by_type: dict[FundType, list[AccountBalance]] = {FundType.CONFERENCE: [], FundType.LOCAL: []}
    for account in accounts:
        snapshot = latest.get(account.id)
        by_type[account.fund_type].append(
            AccountBalance(
                bank_account_id=account.id,
                name=account.name,
                institution=account.institution,
                as_of_date=snapshot.as_of_date if snapshot else None,
                balance=snapshot.balance if snapshot else None,
            )
        )
    start = await opening.load(session)
    after = start.cut(as_of)
    trust_book = (
        start.total(FundType.CONFERENCE, as_of)
        + sum((await income_by_fund(session, FundType.CONFERENCE, as_of, after)).values(), ZERO)
        - await remitted_until(session, as_of, after)
    )
    local_book = (
        start.total(FundType.LOCAL, as_of)
        + sum((await income_by_fund(session, FundType.LOCAL, as_of, after)).values(), ZERO)
        - sum((await spent_by_fund(session, as_of, after)).values(), ZERO)
    )

    def one(fund_type: FundType, book: Decimal) -> Reconciliation:
        rows = by_type[fund_type]
        bank = sum((a.balance for a in rows if a.balance is not None), ZERO)
        return Reconciliation(
            fund_type=fund_type,
            book=book,
            bank=bank,
            difference=bank - book,
            missing=sum(1 for a in rows if a.balance is None),
            accounts=rows,
        )

    return Reconciliations(
        as_of=as_of,
        conference=one(FundType.CONFERENCE, trust_book),
        local=one(FundType.LOCAL, local_book),
    )
