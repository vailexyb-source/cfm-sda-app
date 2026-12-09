"""/fund-requests: the fund request form and its approval chain (BR-EXP-01..04)."""

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.core import audit
from app.modules.auth.dependencies import ContextDep, SessionDep, require, require_any
from app.modules.expenditure import requests as service
from app.modules.expenditure.models import FundRequest, RequestStatus
from app.modules.expenditure.schemas import (
    Acknowledge,
    Action,
    Comment,
    Disburse,
    FinalApproval,
    FundRequestCreate,
    FundRequestDetail,
    FundRequestPage,
    FundsCheck,
    Rejection,
    Retire,
)
from app.modules.users.repository import Principal

router = APIRouter(prefix="/fund-requests", tags=["fund requests"])

Read = Annotated[Principal, Depends(require_any(*service.READERS))]
Create = Annotated[Principal, Depends(require("requests.create"))]


async def _done(
    session: SessionDep, ctx: ContextDep, actor: Principal, request: FundRequest, action: str
) -> FundRequestDetail:
    out = await service.detail(session, request, actor)
    audit.record(
        session,
        ctx,
        action=action,
        entity_type="fund_request",
        entity_id=request.id,
        user_id=actor.user_id,
        after=out.model_dump(mode="json", exclude={"context", "allowed"}),
    )
    await session.commit()
    return out


@router.get("")
async def list_requests(
    session: SessionDep,
    actor: Read,
    status: RequestStatus | None = None,
    department_id: int | None = None,
    mine: bool = False,
    awaiting: Annotated[bool, Query(description="Only requests waiting for me")] = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> FundRequestPage:
    query = service.visible(select(FundRequest), actor)
    if status is not None:
        query = query.where(FundRequest.status == status)
    if department_id is not None:
        query = query.where(FundRequest.department_id == department_id)
    if mine:
        query = query.where(FundRequest.requester_user_id == actor.user_id)
    order = (FundRequest.request_date.desc(), FundRequest.id.desc())
    if awaiting:
        # A to-do list is short: filter in Python with the same rules as the buttons.
        candidates = (
            await session.execute(
                query.where(FundRequest.status.in_(service.OPEN)).order_by(*order)
            )
        ).scalars()
        todo = await service.awaiting(session, actor, list(candidates))
        start = (page - 1) * page_size
        items = todo[start : start + page_size]
        total = len(todo)
    else:
        total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
        items = list(
            (
                await session.execute(
                    query.order_by(*order).offset((page - 1) * page_size).limit(page_size)
                )
            ).scalars()
        )
    return FundRequestPage(
        items=await service.outs(session, items), total=total, page=page, page_size=page_size
    )


@router.post("", status_code=201)
async def create_request(
    body: FundRequestCreate, session: SessionDep, ctx: ContextDep, actor: Create
) -> FundRequestDetail:
    request = await service.create(session, body, actor, ctx)
    return await _done(session, ctx, actor, request, "CREATE")


@router.get("/{request_id}")
async def get_request(request_id: int, session: SessionDep, actor: Read) -> FundRequestDetail:
    request = await service.require_request(session, request_id, actor)
    return await service.detail(session, request, actor)


async def _act(
    request_id: int,
    session: SessionDep,
    ctx: ContextDep,
    actor: Principal,
    action: Action,
    *,
    comment: str | None,
    available: bool | None = None,
    amount: Decimal | None = None,
) -> FundRequestDetail:
    request = await service.require_request(session, request_id, actor, lock=True)
    await service.act(
        session, request, actor, ctx, action, comment=comment, available=available, amount=amount
    )
    return await _done(session, ctx, actor, request, action.upper())


@router.post("/{request_id}/dept-approve")
async def dept_approve(
    request_id: int, body: Comment, session: SessionDep, ctx: ContextDep, actor: Read
) -> FundRequestDetail:
    """Step 2: the department's elder approves (not the applicant)."""
    return await _act(request_id, session, ctx, actor, "dept_approve", comment=body.comment)


@router.post("/{request_id}/dept-reject")
async def dept_reject(
    request_id: int, body: Rejection, session: SessionDep, ctx: ContextDep, actor: Read
) -> FundRequestDetail:
    return await _act(request_id, session, ctx, actor, "dept_reject", comment=body.comment)


@router.post("/{request_id}/funds-check")
async def funds_check(
    request_id: int, body: FundsCheck, session: SessionDep, ctx: ContextDep, actor: Read
) -> FundRequestDetail:
    """Step 3: the treasurer says whether the money is there ("Fedha ipo / haipo")."""
    return await _act(
        request_id,
        session,
        ctx,
        actor,
        "funds_check",
        available=body.available,
        comment=body.comment,
    )


@router.post("/{request_id}/final-approve")
async def final_approve(
    request_id: int, body: FinalApproval, session: SessionDep, ctx: ContextDep, actor: Read
) -> FundRequestDetail:
    """Step 4: the pastor or head elder approves an amount (at most the amount requested)."""
    return await _act(
        request_id,
        session,
        ctx,
        actor,
        "final_approve",
        amount=body.amount_approved,
        comment=body.comment,
    )


@router.post("/{request_id}/final-reject")
async def final_reject(
    request_id: int, body: Rejection, session: SessionDep, ctx: ContextDep, actor: Read
) -> FundRequestDetail:
    return await _act(request_id, session, ctx, actor, "final_reject", comment=body.comment)


@router.post("/{request_id}/cancel")
async def cancel(
    request_id: int, body: Comment, session: SessionDep, ctx: ContextDep, actor: Read
) -> FundRequestDetail:
    """The applicant withdraws the request before it is finally approved."""
    return await _act(request_id, session, ctx, actor, "cancel", comment=body.comment)


@router.post("/{request_id}/disburse")
async def disburse(
    request_id: int, body: Disburse, session: SessionDep, ctx: ContextDep, actor: Read
) -> FundRequestDetail:
    """Step 5: the treasurer pays it, which makes its payment voucher (already approved)."""
    request = await service.require_request(session, request_id, actor, lock=True)
    await service.disburse(session, request, actor, ctx, body)
    return await _done(session, ctx, actor, request, "DISBURSE")


@router.post("/{request_id}/acknowledge")
async def acknowledge(
    request_id: int, body: Acknowledge, session: SessionDep, ctx: ContextDep, actor: Read
) -> FundRequestDetail:
    """Step 6: the amount received, confirmed by the applicant (or recorded by the
    treasurer for them)."""
    request = await service.require_request(session, request_id, actor, lock=True)
    await service.acknowledge(session, request, actor, ctx, body)
    return await _done(session, ctx, actor, request, "ACKNOWLEDGE")


@router.post("/{request_id}/retire")
async def retire(
    request_id: int, body: Retire, session: SessionDep, ctx: ContextDep, actor: Read
) -> FundRequestDetail:
    """How the money was used; the unspent part goes back to the fund (BR-EXP-07)."""
    request = await service.require_request(session, request_id, actor, lock=True)
    await service.retire(session, request, actor, ctx, body)
    return await _done(session, ctx, actor, request, "RETIRE")
