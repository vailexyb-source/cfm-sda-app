"""/deposits and /banking: bank deposits and collected-vs-banked (BR-BNK-02, BR-BNK-03).

Recording and voiding deposits needs banking.manage. The lists and the collected-vs-banked
view are also open to those who may see giving (pastor, auditor): totals only.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.core import audit
from app.modules.auth.dependencies import ContextDep, SessionDep, require, require_any
from app.modules.banking import service
from app.modules.banking.models import BankDeposit
from app.modules.banking.schemas import (
    BatchBanking,
    CollectedVsBanked,
    DepositCreate,
    DepositOut,
    DepositPage,
)
from app.modules.finance_config.models import FundType
from app.modules.receipts.models import RecordStatus
from app.modules.receipts.schemas import Reason
from app.modules.users.repository import Principal

router = APIRouter(tags=["banking"])

Read = Annotated[Principal, Depends(require_any("banking.manage", "giving.read"))]
Manage = Annotated[Principal, Depends(require("banking.manage"))]


def _audit(
    session: SessionDep, ctx: ContextDep, actor: Principal, action: str, out: DepositOut
) -> None:
    audit.record(
        session,
        ctx,
        action=action,
        entity_type="bank_deposit",
        entity_id=out.id,
        user_id=actor.user_id,
        after=out.model_dump(mode="json"),
    )


@router.get("/deposits")
async def list_deposits(
    session: SessionDep,
    _: Read,
    from_date: date | None = None,
    to_date: date | None = None,
    fund_type: FundType | None = None,
    bank_account_id: int | None = None,
    status: RecordStatus | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> DepositPage:
    query = select(BankDeposit)
    if from_date is not None:
        query = query.where(BankDeposit.deposit_date >= from_date)
    if to_date is not None:
        query = query.where(BankDeposit.deposit_date <= to_date)
    if fund_type is not None:
        query = query.where(BankDeposit.fund_type == fund_type)
    if bank_account_id is not None:
        query = query.where(BankDeposit.bank_account_id == bank_account_id)
    if status is not None:
        query = query.where(BankDeposit.status == status)
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    deposits = (
        await session.execute(
            query.order_by(BankDeposit.deposit_date.desc(), BankDeposit.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars()
    return DepositPage(
        items=await service.deposit_outs(session, list(deposits)),
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/deposits/unbanked")
async def unbanked_batches(
    session: SessionDep, _: Manage, fund_type: FundType
) -> list[BatchBanking]:
    """Verified and posted batches with money of this fund type still to bank."""
    return await service.unbanked(session, fund_type)


@router.post("/deposits", status_code=201)
async def create_deposit(
    body: DepositCreate, session: SessionDep, ctx: ContextDep, actor: Manage
) -> DepositOut:
    deposit = await service.create_deposit(session, body, actor.user_id)
    (out,) = await service.deposit_outs(session, [deposit])
    _audit(session, ctx, actor, "CREATE", out)
    await session.commit()
    return out


@router.get("/deposits/{deposit_id}")
async def get_deposit(deposit_id: int, session: SessionDep, _: Read) -> DepositOut:
    (out,) = await service.deposit_outs(
        session, [await service.require_deposit(session, deposit_id)]
    )
    return out


@router.post("/deposits/{deposit_id}/void")
async def void_deposit(
    deposit_id: int, body: Reason, session: SessionDep, ctx: ContextDep, actor: Manage
) -> DepositOut:
    deposit = await service.require_deposit(session, deposit_id, lock=True)
    await service.void_deposit(session, deposit, actor.user_id, body.reason)
    await session.flush()
    await session.refresh(deposit)
    (out,) = await service.deposit_outs(session, [deposit])
    _audit(session, ctx, actor, "VOID", out)
    await session.commit()
    return out


@router.get("/banking/collected-vs-banked")
async def collected_vs_banked(
    session: SessionDep, _: Read, from_date: date, to_date: date
) -> CollectedVsBanked:
    """BR-BNK-03: by batch, by week (Saturday) and for the range, trust and local apart."""
    return await service.collected_vs_banked(session, from_date, to_date)
