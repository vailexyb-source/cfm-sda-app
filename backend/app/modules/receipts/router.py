"""/batches and /receipts: weekly receipt entry and the batch workflow (BR-RCP-01 to 09).

Batches are read by anyone who takes part in receipting or may see individual giving.
Entering needs receipts.write; checking needs receipts.verify (not on a batch you
prepared: BRL-07, also a database CHECK); posting receipts.post; voiding receipts.void.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.core import audit
from app.core.errors import business_rule
from app.modules.auth.dependencies import ContextDep, SessionDep, require, require_any
from app.modules.receipts import service
from app.modules.receipts.models import BatchStatus, CollectionBatch
from app.modules.receipts.schemas import (
    BatchCreate,
    BatchDetail,
    BatchOut,
    BatchPage,
    BatchUpdate,
    CashCount,
    Giver,
    GridSave,
    NumberCheck,
    NumberGaps,
    Reason,
    Verify,
)
from app.modules.users.repository import Principal

router = APIRouter(tags=["receipts"])

Read = Annotated[
    Principal,
    Depends(
        require_any(
            "receipts.write", "receipts.verify", "receipts.post", "receipts.void", "giving.read"
        )
    ),
]
Write = Annotated[Principal, Depends(require("receipts.write"))]
Count = Annotated[Principal, Depends(require_any("receipts.write", "receipts.verify"))]
Check = Annotated[Principal, Depends(require("receipts.verify"))]
Post = Annotated[Principal, Depends(require("receipts.post"))]
Void = Annotated[Principal, Depends(require("receipts.void"))]


def _audit(
    session: SessionDep,
    ctx: ContextDep,
    actor: Principal,
    action: str,
    out: BatchOut,
    extra: dict[str, object] | None = None,
) -> None:
    summary = out.model_dump(mode="json", exclude={"totals", "categories", "receipts"})
    summary["totals"] = out.totals.model_dump(mode="json", exclude={"by_category"})
    audit.record(
        session,
        ctx,
        action=action,
        entity_type="collection_batch",
        entity_id=out.id,
        user_id=actor.user_id,
        after=summary | (extra or {}),
    )


@router.get("/batches")
async def list_batches(
    session: SessionDep,
    _: Read,
    status: BatchStatus | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> BatchPage:
    query = select(CollectionBatch)
    if status is not None:
        query = query.where(CollectionBatch.status == status)
    if from_date is not None:
        query = query.where(CollectionBatch.week_ending_date >= from_date)
    if to_date is not None:
        query = query.where(CollectionBatch.week_ending_date <= to_date)
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    batches = (
        await session.execute(
            query.order_by(CollectionBatch.week_ending_date.desc(), CollectionBatch.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars()
    return BatchPage(
        items=await service.batch_outs(session, list(batches)),
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/batches", status_code=201)
async def create_batch(
    body: BatchCreate, session: SessionDep, ctx: ContextDep, actor: Write
) -> BatchDetail:
    batch = await service.create_batch(session, body, actor.user_id)
    out = await service.batch_detail(session, batch)
    _audit(session, ctx, actor, "CREATE", out)
    await session.commit()
    return out


@router.get("/batches/{batch_id}")
async def get_batch(batch_id: int, session: SessionDep, _: Read) -> BatchDetail:
    return await service.batch_detail(session, await service.require_batch(session, batch_id))


@router.patch("/batches/{batch_id}")
async def update_batch(
    batch_id: int, body: BatchUpdate, session: SessionDep, ctx: ContextDep, actor: Write
) -> BatchDetail:
    batch = await service.require_batch(session, batch_id, lock=True)
    await service.update_batch(session, batch, body)
    await session.flush()
    out = await service.batch_detail(session, batch)
    _audit(session, ctx, actor, "UPDATE", out)
    await session.commit()
    return out


@router.put("/batches/{batch_id}/receipts")
async def save_receipts(
    batch_id: int, body: GridSave, session: SessionDep, ctx: ContextDep, actor: Write
) -> BatchDetail:
    """Saves the whole grid (DRAFT or REJECTED): splits and totals are calculated here."""
    batch = await service.require_batch(session, batch_id, lock=True)
    await service.save_grid(session, batch, body.rows, actor.user_id)
    out = await service.batch_detail(session, batch)
    _audit(session, ctx, actor, "SAVE_RECEIPTS", out)
    await session.commit()
    return out


@router.put("/batches/{batch_id}/cash-count")
async def set_cash_count(
    batch_id: int, body: CashCount, session: SessionDep, ctx: ContextDep, actor: Count
) -> BatchDetail:
    batch = await service.require_batch(session, batch_id, lock=True)
    await service.set_cash_count(session, batch, body)
    await session.flush()
    out = await service.batch_detail(session, batch)
    _audit(session, ctx, actor, "CASH_COUNT", out)
    await session.commit()
    return out


@router.post("/batches/{batch_id}/submit")
async def submit_batch(
    batch_id: int, session: SessionDep, ctx: ContextDep, actor: Write
) -> BatchDetail:
    batch = await service.require_batch(session, batch_id, lock=True)
    await service.submit(session, batch)
    await session.flush()
    out = await service.batch_detail(session, batch)
    _audit(session, ctx, actor, "SUBMIT", out)
    await session.commit()
    return out


@router.post("/batches/{batch_id}/verify")
async def verify_batch(
    batch_id: int, body: Verify, session: SessionDep, ctx: ContextDep, actor: Check
) -> BatchDetail:
    batch = await service.require_batch(session, batch_id, lock=True)
    await service.verify(session, batch, actor.user_id, body.note)
    await session.flush()
    out = await service.batch_detail(session, batch)
    _audit(session, ctx, actor, "VERIFY", out, {"note": body.note})
    await session.commit()
    return out


@router.post("/batches/{batch_id}/reject")
async def reject_batch(
    batch_id: int, body: Reason, session: SessionDep, ctx: ContextDep, actor: Check
) -> BatchDetail:
    batch = await service.require_batch(session, batch_id, lock=True)
    await service.reject(session, batch, actor.user_id, body.reason)
    await session.flush()
    out = await service.batch_detail(session, batch)
    _audit(session, ctx, actor, "REJECT", out)
    await session.commit()
    return out


@router.post("/batches/{batch_id}/post")
async def post_batch(
    batch_id: int, session: SessionDep, ctx: ContextDep, actor: Post
) -> BatchDetail:
    batch = await service.require_batch(session, batch_id, lock=True)
    await service.post(session, batch, actor.user_id)
    await session.flush()
    out = await service.batch_detail(session, batch)
    _audit(session, ctx, actor, "POST", out)
    await session.commit()
    return out


@router.post("/receipts/{receipt_id}/void")
async def void_receipt(
    receipt_id: int, body: Reason, session: SessionDep, ctx: ContextDep, actor: Void
) -> BatchDetail:
    receipt = await service.void_receipt(session, receipt_id, actor.user_id, body.reason)
    await session.flush()
    audit.record(
        session,
        ctx,
        action="VOID",
        entity_type="receipt",
        entity_id=receipt.id,
        user_id=actor.user_id,
        after={
            "receipt_no": receipt.receipt_no,
            "batch_id": receipt.batch_id,
            "total_amount": str(receipt.total_amount),
            "reason": body.reason,
        },
    )
    batch = await service.require_batch(session, receipt.batch_id)
    out = await service.batch_detail(session, batch)
    await session.commit()
    return out


@router.get("/receipts/givers")
async def search_givers(
    session: SessionDep, _: Write, q: Annotated[str, Query(max_length=100)]
) -> list[Giver]:
    """Type-ahead for the grid: names and numbers only (receipt entry needs no more)."""
    return await service.search_givers(session, q)


@router.get("/receipts/check-number")
async def check_number(
    session: SessionDep, _: Read, no: Annotated[str, Query(min_length=1, max_length=30)]
) -> NumberCheck:
    batch_id = await service.number_owner(session, no)
    return NumberCheck(taken=batch_id is not None, batch_id=batch_id)


@router.get("/receipts/number-gaps")
async def number_gaps(
    session: SessionDep,
    _: Read,
    from_no: Annotated[int, Query(ge=0)],
    to_no: Annotated[int, Query(ge=0)],
) -> NumberGaps:
    """BR-RCP-04: unused numbers of the pre-printed receipt books in a range."""
    if to_no < from_no or to_no - from_no > 10_000:
        raise business_rule("RANGE_INVALID", "Give a range of at most 10,000 numbers")
    return await service.number_gaps(session, from_no, to_no)
