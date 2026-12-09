"""/vouchers and /reports/expenditure: payment vouchers and the Matumizi register
(BR-EXP-05..09, BR-RPT-03)."""

from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.core import audit
from app.core.exports import XLSX, attachment
from app.modules.auth.dependencies import ContextDep, SessionDep, require, require_any
from app.modules.expenditure import vouchers as service
from app.modules.expenditure.models import PaymentVoucher, VoucherStatus
from app.modules.expenditure.render import expenditure_xlsx
from app.modules.expenditure.schemas import (
    ExpenditureRegister,
    VoucherAction,
    VoucherCreate,
    VoucherOut,
    VoucherPage,
)
from app.modules.receipts.schemas import Reason
from app.modules.users.repository import Principal

router = APIRouter(tags=["payment vouchers"])

Read = Annotated[Principal, Depends(require_any(*service.READERS))]
Write = Annotated[Principal, Depends(require("vouchers.write"))]
Act = Annotated[Principal, Depends(require_any("vouchers.approve", "vouchers.post"))]


async def _done(
    session: SessionDep, ctx: ContextDep, actor: Principal, voucher: PaymentVoucher, action: str
) -> VoucherOut:
    out = await service.out(session, voucher, actor)
    audit.record(
        session,
        ctx,
        action=action,
        entity_type="payment_voucher",
        entity_id=voucher.id,
        user_id=actor.user_id,
        after=out.model_dump(mode="json", exclude={"allowed"}),
    )
    await session.commit()
    return out


@router.get("/vouchers")
async def list_vouchers(
    session: SessionDep,
    actor: Read,
    from_date: date | None = None,
    to_date: date | None = None,
    status: VoucherStatus | None = None,
    department_id: int | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> VoucherPage:
    query = service.visible(select(PaymentVoucher), actor)
    if from_date is not None:
        query = query.where(PaymentVoucher.pv_date >= from_date)
    if to_date is not None:
        query = query.where(PaymentVoucher.pv_date <= to_date)
    if status is not None:
        query = query.where(PaymentVoucher.status == status)
    if department_id is not None:
        query = query.where(PaymentVoucher.department_id == department_id)
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = await session.execute(
        query.order_by(PaymentVoucher.pv_date.desc(), PaymentVoucher.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return VoucherPage(
        items=await service.outs(session, list(rows.scalars()), actor),
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/vouchers", status_code=201)
async def create_voucher(
    body: VoucherCreate, session: SessionDep, ctx: ContextDep, actor: Write
) -> VoucherOut:
    """A voucher raised directly (BR-EXP-06): it waits in DRAFT for an approver."""
    voucher = await service.create(session, body, actor.user_id)
    return await _done(session, ctx, actor, voucher, "CREATE")


@router.get("/vouchers/{voucher_id}")
async def get_voucher(voucher_id: int, session: SessionDep, actor: Read) -> VoucherOut:
    return await service.out(
        session, await service.require_voucher(session, voucher_id, actor), actor
    )


async def _act(
    voucher_id: int,
    session: SessionDep,
    ctx: ContextDep,
    actor: Principal,
    action: VoucherAction,
    reason: str | None = None,
) -> VoucherOut:
    voucher = await service.require_voucher(session, voucher_id, actor, lock=True)
    await service.act(session, voucher, actor, action, reason)
    return await _done(session, ctx, actor, voucher, action.upper())


@router.post("/vouchers/{voucher_id}/approve")
async def approve_voucher(
    voucher_id: int, session: SessionDep, ctx: ContextDep, actor: Act
) -> VoucherOut:
    """The pastor or head elder approves a draft (not one they prepared)."""
    return await _act(voucher_id, session, ctx, actor, "approve")


@router.post("/vouchers/{voucher_id}/post")
async def post_voucher(
    voucher_id: int, session: SessionDep, ctx: ContextDep, actor: Act
) -> VoucherOut:
    """The treasurer posts an approved voucher: the money leaves its fund."""
    return await _act(voucher_id, session, ctx, actor, "post")


@router.post("/vouchers/{voucher_id}/void")
async def void_voucher(
    voucher_id: int, body: Reason, session: SessionDep, ctx: ContextDep, actor: Act
) -> VoucherOut:
    """Correction of a voucher (BR-EXP-08): it stays on record, marked void."""
    return await _act(voucher_id, session, ctx, actor, "void", body.reason)


@router.get(
    "/reports/expenditure",
    response_model=ExpenditureRegister,
    responses={200: {"content": {XLSX: {}}, "description": "As JSON or as an Excel file"}},
)
async def expenditure(
    session: SessionDep,
    ctx: ContextDep,
    actor: Annotated[Principal, Depends(require_any("reports.financial", "vouchers.post"))],
    from_date: date,
    to_date: date,
    format: Literal["json", "xlsx"] = "json",
) -> Any:
    """Matumizi ya Kanisa Mahalia: posted vouchers of a period, with totals by department."""
    report = await service.register(session, actor, from_date, to_date)
    if format == "json":
        return report
    audit.record(
        session,
        ctx,
        action="EXPORT",
        entity_type="report",
        user_id=actor.user_id,
        after={
            "report": "expenditure",
            "from_date": from_date.isoformat(),
            "to_date": to_date.isoformat(),
            "format": format,
        },
    )
    await session.commit()
    return attachment(
        expenditure_xlsx(report),
        XLSX,
        f"matumizi-{from_date.isoformat()}-{to_date.isoformat()}.xlsx",
    )
