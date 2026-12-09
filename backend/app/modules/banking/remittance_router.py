"""/remittances, /bank-balances and /reports/remittance: trust money sent to the
Conference and the actual bank balances (BR-BNK-04, BR-BNK-05, BR-RPT-07).

Recording needs banking.manage. Reading is also open to financial report readers for the
whole church (pastor, auditor, board): totals, no individual giving.
"""

from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.core import audit
from app.core.clock import church_today
from app.core.errors import forbidden
from app.core.exports import XLSX, attachment
from app.modules.auth.dependencies import ContextDep, SessionDep, require, require_any
from app.modules.banking import bank_balances, remittances
from app.modules.banking.models import BankBalanceSnapshot, ConferenceRemittance
from app.modules.banking.render import remittance_xlsx
from app.modules.banking.schemas import (
    BalanceOut,
    BalancePage,
    BalanceRecord,
    Outstanding,
    Reconciliations,
    RemittanceCreate,
    RemittanceOut,
    RemittanceStatement,
)
from app.modules.receipts.models import RecordStatus
from app.modules.receipts.schemas import Reason
from app.modules.users.repository import Principal

router = APIRouter(tags=["remittances and bank balances"])

Manage = Annotated[Principal, Depends(require("banking.manage"))]


async def _reader(
    actor: Annotated[Principal, Depends(require_any("banking.manage", "reports.financial"))],
) -> Principal:
    """banking.manage, or reports.financial for the whole church (not one department)."""
    if not actor.has("banking.manage") and actor.department_scope("reports.financial") is not None:
        raise forbidden()
    return actor


Read = Annotated[Principal, Depends(_reader)]
Year = Annotated[int, Query(ge=2000, le=2100)]
Month = Annotated[int, Query(ge=1, le=12)]


def _audit(
    session: SessionDep,
    ctx: ContextDep,
    actor: Principal,
    action: str,
    entity_type: str,
    entity_id: int,
    after: dict[str, Any],
    before: dict[str, Any] | None = None,
) -> None:
    audit.record(
        session,
        ctx,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        user_id=actor.user_id,
        before=before,
        after=after,
    )


# --- Remittances -----------------------------------------------------------------------


@router.get("/remittances")
async def list_remittances(
    session: SessionDep,
    _: Read,
    year: Year,
    month: Annotated[int | None, Query(ge=1, le=12)] = None,
    status: RecordStatus | None = None,
) -> list[RemittanceOut]:
    query = select(ConferenceRemittance).where(ConferenceRemittance.period_year == year)
    if month is not None:
        query = query.where(ConferenceRemittance.period_month == month)
    if status is not None:
        query = query.where(ConferenceRemittance.status == status)
    rows = await session.execute(
        query.order_by(
            ConferenceRemittance.period_month.desc(),
            ConferenceRemittance.remittance_date.desc(),
            ConferenceRemittance.id.desc(),
        )
    )
    return await remittances.outs(session, list(rows.scalars()))


@router.get("/remittances/outstanding")
async def outstanding(session: SessionDep, _: Read, year: Year, month: Month) -> Outstanding:
    """What the month still owes the Conference, fund by fund, and earlier arrears."""
    return await remittances.outstanding(session, year, month)


@router.post("/remittances", status_code=201)
async def create_remittance(
    body: RemittanceCreate, session: SessionDep, ctx: ContextDep, actor: Manage
) -> RemittanceOut:
    remittance = await remittances.create(session, body, actor.user_id)
    (out,) = await remittances.outs(session, [remittance])
    _audit(
        session, ctx, actor, "CREATE", "conference_remittance", out.id, out.model_dump(mode="json")
    )
    await session.commit()
    return out


@router.get("/remittances/{remittance_id}")
async def get_remittance(remittance_id: int, session: SessionDep, _: Read) -> RemittanceOut:
    (out,) = await remittances.outs(
        session, [await remittances.require_remittance(session, remittance_id)]
    )
    return out


@router.post("/remittances/{remittance_id}/void")
async def void_remittance(
    remittance_id: int, body: Reason, session: SessionDep, ctx: ContextDep, actor: Manage
) -> RemittanceOut:
    remittance = await remittances.require_remittance(session, remittance_id, lock=True)
    await remittances.void(session, remittance, actor.user_id, body.reason)
    await session.refresh(remittance)
    (out,) = await remittances.outs(session, [remittance])
    _audit(
        session, ctx, actor, "VOID", "conference_remittance", out.id, out.model_dump(mode="json")
    )
    await session.commit()
    return out


# --- Bank balances ---------------------------------------------------------------------


@router.get("/bank-balances")
async def list_balances(
    session: SessionDep,
    _: Read,
    bank_account_id: int | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> BalancePage:
    query = select(BankBalanceSnapshot)
    if bank_account_id is not None:
        query = query.where(BankBalanceSnapshot.bank_account_id == bank_account_id)
    if from_date is not None:
        query = query.where(BankBalanceSnapshot.as_of_date >= from_date)
    if to_date is not None:
        query = query.where(BankBalanceSnapshot.as_of_date <= to_date)
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = await session.execute(
        query.order_by(BankBalanceSnapshot.as_of_date.desc(), BankBalanceSnapshot.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return BalancePage(
        items=await bank_balances.outs(session, list(rows.scalars())),
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/bank-balances")
async def record_balance(
    body: BalanceRecord, session: SessionDep, ctx: ContextDep, actor: Manage
) -> BalanceOut:
    """Records an account's balance on a day; a second entry for that day replaces it."""
    snapshot, before = await bank_balances.record(session, body, actor.user_id)
    (out,) = await bank_balances.outs(session, [snapshot])
    _audit(
        session,
        ctx,
        actor,
        "CREATE" if before is None else "UPDATE",
        "bank_balance",
        out.id,
        out.model_dump(mode="json"),
        before,
    )
    await session.commit()
    return out


@router.get("/bank-balances/reconciliation")
async def reconciliation(
    session: SessionDep, _: Read, as_of: date | None = None
) -> Reconciliations:
    """Salio Halisi Benki against the books, trust and local apart (default: today)."""
    return await bank_balances.reconciliation(session, as_of or church_today())


# --- The statement ---------------------------------------------------------------------


@router.get(
    "/reports/remittance",
    response_model=RemittanceStatement,
    responses={200: {"content": {XLSX: {}}, "description": "As JSON or as an Excel file"}},
)
async def remittance_statement(
    session: SessionDep,
    ctx: ContextDep,
    actor: Read,
    year: Year,
    format: Literal["json", "xlsx"] = "json",
) -> Any:
    """BR-RPT-07: what each month owed the Conference and what was sent."""
    report = await remittances.statement(session, year)
    if format == "json":
        return report
    audit.record(
        session,
        ctx,
        action="EXPORT",
        entity_type="report",
        user_id=actor.user_id,
        after={"report": "remittance", "year": year, "format": format},
    )
    await session.commit()
    return attachment(remittance_xlsx(report), XLSX, f"fedha-za-konferensi-{year}.xlsx")
