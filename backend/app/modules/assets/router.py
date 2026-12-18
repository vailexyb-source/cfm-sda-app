"""/asset-categories, /assets and /asset-disposals (BR-AST-01..08).

Reading follows the reader's scope (service.read_scope): the whole register, a
department's assets, or the assets in the reader's care.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core import audit
from app.core.clock import church_today
from app.core.errors import not_found
from app.core.security import utcnow
from app.modules.assets import service
from app.modules.assets.models import AssetCategory, AssetDisposal, AssetStatus, DisposalStatus
from app.modules.assets.schemas import (
    AssetCreate,
    AssetList,
    AssetOut,
    AssetUpdate,
    CategoryCreate,
    CategoryOut,
    CategoryUpdate,
    DisposalClosing,
    DisposalCompletion,
    DisposalCreate,
    DisposalDecision,
    DisposalOut,
)
from app.modules.assets.service import AssetFilter, DisposalFilter
from app.modules.auth.dependencies import ContextDep, PrincipalDep, SessionDep, require
from app.modules.users.repository import Principal

categories_router = APIRouter(prefix="/asset-categories", tags=["assets"])
assets_router = APIRouter(prefix="/assets", tags=["assets"])
disposals_router = APIRouter(prefix="/asset-disposals", tags=["assets"])

Read = Annotated[Principal, Depends(require(service.READ))]
Manage = Annotated[Principal, Depends(require(service.MANAGE))]
Approve = Annotated[Principal, Depends(require(service.APPROVE))]


# --- Categories ------------------------------------------------------------------------


@categories_router.get("")
async def list_categories(session: SessionDep, actor: Read) -> list[CategoryOut]:
    rows = await session.execute(select(AssetCategory).order_by(AssetCategory.name))
    return [CategoryOut.model_validate(c) for c in rows.scalars()]


@categories_router.post("", status_code=201)
async def create_category(
    body: CategoryCreate, session: SessionDep, ctx: ContextDep, actor: Manage
) -> CategoryOut:
    category = await service.create_category(session, body)
    out = CategoryOut.model_validate(category)
    audit.record(
        session,
        ctx,
        action="CREATE",
        entity_type="asset_category",
        entity_id=category.id,
        user_id=actor.user_id,
        after=out.model_dump(mode="json"),
    )
    await session.commit()
    return out


@categories_router.patch("/{category_id}")
async def update_category(
    category_id: int, body: CategoryUpdate, session: SessionDep, ctx: ContextDep, actor: Manage
) -> CategoryOut:
    category = await service.update_category(session, category_id, body)
    out = CategoryOut.model_validate(category)
    audit.record(
        session,
        ctx,
        action="UPDATE",
        entity_type="asset_category",
        entity_id=category.id,
        user_id=actor.user_id,
        after=out.model_dump(mode="json"),
    )
    await session.commit()
    return out


# --- Assets ----------------------------------------------------------------------------


@assets_router.get("")
async def list_assets(
    session: SessionDep,
    actor: Read,
    q: str | None = None,
    category_id: int | None = None,
    department_id: int | None = None,
    status: Annotated[list[AssetStatus] | None, Query()] = None,
    expiring_within_days: Annotated[int | None, Query(ge=0, le=3650)] = None,
    expiring: bool = False,
) -> AssetList:
    """The register in the reader's scope, by tag, with the listed assets' total cost
    (BR-AST-07). expiring_within_days: assets with an expiry date up to that many days
    ahead, expired ones included (BR-AST-03; never those without an expiry, BRL-11).
    expiring=true: the same within the church's alert days (settings)."""
    if expiring and expiring_within_days is None:
        expiring_within_days = await service.alert_days(session)
    where = AssetFilter(
        q=q,
        category_id=category_id,
        department_id=department_id,
        statuses=status or [],
        expiring_within_days=expiring_within_days,
    )
    return await service.register(session, actor, where, church_today())


@assets_router.get("/{asset_id}")
async def get_asset(asset_id: int, session: SessionDep, actor: Read) -> AssetOut:
    """With its history (BR-AST-04) and disposals."""
    return await service.one(session, actor, asset_id, church_today())


@assets_router.post("", status_code=201)
async def create_asset(
    body: AssetCreate, session: SessionDep, ctx: ContextDep, actor: Manage
) -> AssetOut:
    asset = await service.create_asset(session, body, actor.user_id, church_today())
    audit.record(
        session,
        ctx,
        action="CREATE",
        entity_type="asset",
        entity_id=asset.id,
        user_id=actor.user_id,
        after=service.snapshot(asset),
    )
    await session.commit()
    return await service.one(session, actor, asset.id, church_today())


@assets_router.patch("/{asset_id}")
async def update_asset(
    asset_id: int, body: AssetUpdate, session: SessionDep, ctx: ContextDep, actor: PrincipalDep
) -> AssetOut:
    """The treasurer or administrator changes any field; the person keeping the asset
    changes its condition and location only. Disposed assets do not change (BRL-10)."""
    asset = await service.require_asset(session, asset_id, lock=True)
    if not service.read_scope(actor).sees(asset) and not actor.has(service.MANAGE):
        raise not_found("ASSET_NOT_FOUND", "Asset not found")
    before = service.snapshot(asset)
    await service.update_asset(session, actor, asset, body, church_today())
    after = service.snapshot(asset)
    if after != before or body.note:
        audit.record(
            session,
            ctx,
            action="UPDATE",
            entity_type="asset",
            entity_id=asset.id,
            user_id=actor.user_id,
            before={k: v for k, v in before.items() if after[k] != v},
            after={k: v for k, v in after.items() if before[k] != v} | {"note": body.note},
        )
    await session.commit()
    await session.refresh(asset)  # amounts as stored
    return await service.one(session, actor, asset.id, church_today())


@assets_router.post("/{asset_id}/disposals", status_code=201)
async def request_disposal(
    asset_id: int, body: DisposalCreate, session: SessionDep, ctx: ContextDep, actor: Manage
) -> DisposalOut:
    """BR-AST-05: the asset is pending disposal until it is decided."""
    asset = await service.require_asset(session, asset_id, lock=True)
    disposal = await service.request_disposal(session, asset, body, actor.user_id, church_today())
    return await _done(session, ctx, actor, disposal, "CREATE")


# --- Disposals -------------------------------------------------------------------------


async def _done(
    session: SessionDep, ctx: ContextDep, actor: Principal, disposal: AssetDisposal, action: str
) -> DisposalOut:
    await session.flush()
    await session.refresh(disposal)  # amounts as stored
    out = await service.one_disposal(session, actor, disposal.id)
    audit.record(
        session,
        ctx,
        action=action,
        entity_type="asset_disposal",
        entity_id=disposal.id,
        user_id=actor.user_id,
        after=out.model_dump(mode="json", exclude={"allowed"}),
    )
    await session.commit()
    return out


@disposals_router.get("")
async def list_disposals(
    session: SessionDep,
    actor: Read,
    status: Annotated[list[DisposalStatus] | None, Query()] = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> list[DisposalOut]:
    """Newest first. date_from/date_to: by disposal date, i.e. completed disposals of a
    period (BR-AST-07)."""
    where = DisposalFilter(statuses=status or [], date_from=date_from, date_to=date_to)
    return await service.disposals(session, actor, where)


@disposals_router.post("/{disposal_id}/approve")
async def approve_disposal(
    disposal_id: int, body: DisposalDecision, session: SessionDep, ctx: ContextDep, actor: Approve
) -> DisposalOut:
    """By the Pastor alone (board answer Q6), with the board minute."""
    disposal, asset = await service.require_disposal(session, disposal_id)
    service.decide(session, disposal, asset, True, body, actor.user_id, utcnow(), church_today())
    return await _done(session, ctx, actor, disposal, "APPROVE")


@disposals_router.post("/{disposal_id}/reject")
async def reject_disposal(
    disposal_id: int, body: DisposalDecision, session: SessionDep, ctx: ContextDep, actor: Approve
) -> DisposalOut:
    """With a comment; the asset returns to its status before."""
    disposal, asset = await service.require_disposal(session, disposal_id)
    service.decide(session, disposal, asset, False, body, actor.user_id, utcnow(), church_today())
    return await _done(session, ctx, actor, disposal, "REJECT")


@disposals_router.post("/{disposal_id}/complete")
async def complete_disposal(
    disposal_id: int,
    body: DisposalCompletion,
    session: SessionDep,
    ctx: ContextDep,
    actor: Manage,
) -> DisposalOut:
    """The asset becomes Disposed and is not changed any more (BRL-10)."""
    disposal, asset = await service.require_disposal(session, disposal_id)
    service.complete(session, disposal, asset, body, actor.user_id, utcnow(), church_today())
    return await _done(session, ctx, actor, disposal, "COMPLETE")


@disposals_router.post("/{disposal_id}/cancel")
async def cancel_disposal(
    disposal_id: int, body: DisposalClosing, session: SessionDep, ctx: ContextDep, actor: Manage
) -> DisposalOut:
    """Withdrawn before completion; the asset returns to its status before."""
    disposal, asset = await service.require_disposal(session, disposal_id)
    service.cancel(session, disposal, asset, body, actor.user_id, utcnow(), church_today())
    return await _done(session, ctx, actor, disposal, "CANCEL")
