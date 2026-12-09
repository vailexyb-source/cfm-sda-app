"""/periods: month close (BR-PRD-01) and reopen (BR-PRD-02)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core import audit
from app.core.clock import church_today
from app.modules.auth.dependencies import ContextDep, SessionDep, require, require_any
from app.modules.periods import service
from app.modules.periods.schemas import PeriodOut, Reopen
from app.modules.users.repository import Principal

router = APIRouter(prefix="/periods", tags=["periods"])

Read = Annotated[
    Principal, Depends(require_any("periods.close", "periods.reopen", "reports.financial"))
]
Close = Annotated[Principal, Depends(require("periods.close"))]
ReopenDep = Annotated[Principal, Depends(require("periods.reopen"))]


@router.get("")
async def list_periods(
    session: SessionDep,
    _: Read,
    year: Annotated[int | None, Query(ge=2000, le=2100)] = None,
) -> list[PeriodOut]:
    """The twelve months of a year; open months that have started say what stops closing."""
    return await service.period_outs(session, year or church_today().year)


async def _one(session: SessionDep, year: int, month: int) -> PeriodOut:
    (out,) = await service.period_outs(session, year, [month])
    return out


@router.post("/{year}/{month}/close")
async def close_period(
    year: int, month: int, session: SessionDep, ctx: ContextDep, actor: Close
) -> PeriodOut:
    await service.close(session, year, month, actor.user_id)
    await session.flush()
    out = await _one(session, year, month)
    audit.record(
        session,
        ctx,
        action="CLOSE",
        entity_type="fiscal_period",
        entity_id=f"{year}-{month:02d}",
        user_id=actor.user_id,
        after=out.model_dump(mode="json"),
    )
    await session.commit()
    return out


@router.post("/{year}/{month}/reopen")
async def reopen_period(
    year: int, month: int, body: Reopen, session: SessionDep, ctx: ContextDep, actor: ReopenDep
) -> PeriodOut:
    await service.reopen(session, year, month, actor.user_id, body.reason)
    await session.flush()
    out = await _one(session, year, month)
    audit.record(
        session,
        ctx,
        action="REOPEN",
        entity_type="fiscal_period",
        entity_id=f"{year}-{month:02d}",
        user_id=actor.user_id,
        after=out.model_dump(mode="json"),
    )
    await session.commit()
    return out
