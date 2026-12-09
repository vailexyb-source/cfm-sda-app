"""/budgets: prepare, approve, revise and copy the annual budget (BR-BUD-01..05).

budgets.manage prepares and revises; budgets.approve approves. Financial report readers
see budgets too; a department-limited reader sees only their departments' expense lines.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core import audit
from app.modules.auth.dependencies import ContextDep, SessionDep, require, require_any
from app.modules.budgets import service
from app.modules.budgets.models import Budget
from app.modules.budgets.schemas import (
    Approval,
    BudgetCreate,
    BudgetDetail,
    BudgetLines,
    BudgetOut,
)
from app.modules.users.repository import Principal

router = APIRouter(prefix="/budgets", tags=["budgets"])

Read = Annotated[
    Principal, Depends(require_any("budgets.manage", "budgets.approve", "reports.financial"))
]
Manage = Annotated[Principal, Depends(require("budgets.manage"))]
Approve = Annotated[Principal, Depends(require("budgets.approve"))]
Year = Annotated[int, Query(ge=2000, le=2100)]


async def _done(
    session: SessionDep, ctx: ContextDep, actor: Principal, budget: Budget, action: str
) -> BudgetDetail:
    out = await service.detail(session, budget, actor)
    audit.record(
        session,
        ctx,
        action=action,
        entity_type="budget",
        entity_id=budget.id,
        user_id=actor.user_id,
        after=out.model_dump(mode="json", exclude={"allowed"}),
    )
    await session.commit()
    return out


@router.get("")
async def list_budgets(
    session: SessionDep, actor: Read, fiscal_year: Year | None = None
) -> list[BudgetOut]:
    query = select(Budget).order_by(Budget.fiscal_year.desc(), Budget.revision_no.desc())
    if fiscal_year is not None:
        query = query.where(Budget.fiscal_year == fiscal_year)
    return await service.outs(session, list((await session.execute(query)).scalars()), actor)


@router.post("", status_code=201)
async def create_budget(
    body: BudgetCreate, session: SessionDep, ctx: ContextDep, actor: Manage
) -> BudgetDetail:
    """A new, empty draft for a year that has no budget yet."""
    budget = await service.create(session, body.fiscal_year, body.notes, actor.user_id)
    return await _done(session, ctx, actor, budget, "CREATE")


@router.get("/{budget_id}")
async def get_budget(budget_id: int, session: SessionDep, actor: Read) -> BudgetDetail:
    return await service.detail(session, await service.require_budget(session, budget_id), actor)


@router.put("/{budget_id}/lines")
async def save_lines(
    budget_id: int, body: BudgetLines, session: SessionDep, ctx: ContextDep, actor: Manage
) -> BudgetDetail:
    """Replaces a draft's lines (formula lines are worked out here)."""
    budget = await service.require_budget(session, budget_id, lock=True)
    await service.save_lines(session, budget, body)
    return await _done(session, ctx, actor, budget, "UPDATE")


@router.post("/{budget_id}/approve")
async def approve_budget(
    budget_id: int, body: Approval, session: SessionDep, ctx: ContextDep, actor: Approve
) -> BudgetDetail:
    """Approves a draft with the board minute; the year's previous approved budget is
    superseded."""
    budget = await service.require_budget(session, budget_id)
    await service.approve(session, budget, actor, body.board_minute_ref)
    return await _done(session, ctx, actor, budget, "APPROVE")


@router.post("/{budget_id}/revise", status_code=201)
async def revise_budget(
    budget_id: int, session: SessionDep, ctx: ContextDep, actor: Manage
) -> BudgetDetail:
    """A new draft revision copied from the approved budget."""
    budget = await service.require_budget(session, budget_id)
    revision = await service.revise(session, budget, actor.user_id)
    return await _done(session, ctx, actor, revision, "CREATE")


@router.post("/{budget_id}/copy-from/{year}")
async def copy_from(
    budget_id: int,
    year: int,
    session: SessionDep,
    ctx: ContextDep,
    actor: Manage,
    source: Literal["budget", "actuals"] = "budget",
) -> BudgetDetail:
    """Fills a draft from another year's budget or actuals (replacing its lines)."""
    budget = await service.require_budget(session, budget_id, lock=True)
    await service.copy_from(session, budget, source, year)
    return await _done(session, ctx, actor, budget, "UPDATE")
