"""/reports (System Design API catalog). Each report is JSON for the screen, or a PDF or
Excel file with ?format=pdf|xlsx; file downloads are written to the audit log
(Security §6: every PDF and Excel export).

Taarifa ya Mwezi covers the whole church, so a department-limited reports.financial
grant (department leaders) is not enough for it.
"""

from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.audit import RequestContext
from app.core.clock import church_today
from app.core.errors import business_rule, not_found
from app.core.exports import PDF, XLSX, attachment
from app.modules.assets import service as assets
from app.modules.assets.models import AssetStatus
from app.modules.auth.dependencies import (
    ContextDep,
    PrincipalDep,
    SessionDep,
    require,
    require_unscoped,
)
from app.modules.leadership import service as leadership
from app.modules.members.models import MembershipStatus
from app.modules.reports import giving, registers, render, service, ytd
from app.modules.reports.schemas import (
    IncomeExpenditureReport,
    ListReport,
    MonthlyConferenceReport,
)
from app.modules.users.repository import Principal

router = APIRouter(prefix="/reports", tags=["reports"])

ReadFinancial = Annotated[Principal, Depends(require_unscoped("reports.financial"))]


@router.get(
    "/monthly-conference",
    response_model=MonthlyConferenceReport,
    responses={
        200: {
            "content": {PDF: {}, XLSX: {}},
            "description": "The report as JSON, or as a PDF or Excel file",
        }
    },
)
async def monthly_conference(
    session: SessionDep,
    ctx: ContextDep,
    actor: ReadFinancial,
    year: Annotated[int, Query(ge=2000, le=2100)],
    month: Annotated[int, Query(ge=1, le=12)],
    format: Literal["json", "pdf", "xlsx"] = "json",
) -> Any:
    """Taarifa ya Mwezi (BR-RPT-02): trust and local funds by week, banked and difference."""
    report = await service.monthly_conference(session, year, month)
    if format == "json":
        return report
    if format == "pdf":
        content, media_type = render.monthly_conference_pdf(report), PDF
    else:
        content, media_type = render.monthly_conference_xlsx(report), XLSX
    audit.record(
        session,
        ctx,
        action="EXPORT",
        entity_type="report",
        user_id=actor.user_id,
        after={"report": "monthly-conference", "year": year, "month": month, "format": format},
    )
    await session.commit()
    return attachment(content, media_type, render.filename(report, format))


@router.get(
    "/income-expenditure-budget",
    response_model=IncomeExpenditureReport,
    responses={
        200: {
            "content": {PDF: {}, XLSX: {}},
            "description": "The report as JSON, or as a PDF or Excel file",
        }
    },
)
async def income_expenditure_budget(
    session: SessionDep,
    ctx: ContextDep,
    actor: ReadFinancial,
    year: Annotated[int, Query(ge=2000, le=2100)],
    month: Annotated[int, Query(ge=1, le=12)],
    format: Literal["json", "pdf", "xlsx"] = "json",
) -> Any:
    """Income & Expenditure vs Budget, year to date (BR-RPT-04): actual, budget to date
    (annual x m / 12), variance; Salio and Salio Halisi Benki."""
    report = await ytd.income_expenditure(session, year, month)
    if format == "json":
        return report
    if format == "pdf":
        content, media_type = render.income_expenditure_pdf(report), PDF
    else:
        content, media_type = render.income_expenditure_xlsx(report), XLSX
    audit.record(
        session,
        ctx,
        action="EXPORT",
        entity_type="report",
        user_id=actor.user_id,
        after={
            "report": "income-expenditure-budget",
            "year": year,
            "month": month,
            "format": format,
        },
    )
    await session.commit()
    return attachment(content, media_type, render.ytd_filename(report, format))


# --- Printed lists: leadership, membership, assets (BR-RPT-09..11) ---------------------

LIST_RESPONSES: dict[int | str, dict[str, Any]] = {
    200: {
        "content": {PDF: {}, XLSX: {}},
        "description": "The list as JSON, or as a PDF or Excel file",
    }
}
ReadMembers = Annotated[Principal, Depends(require_unscoped("members.read"))]
ReadAssets = Annotated[Principal, Depends(require(assets.READ))]
ReadGiving = Annotated[Principal, Depends(require_unscoped("giving.read"))]
OwnGiving = Annotated[Principal, Depends(require("giving.own"))]


def _period(date_from: date | None, date_to: date | None, today: date) -> tuple[date, date]:
    """Default: this calendar year."""
    first = date_from or date(today.year, 1, 1)
    last = date_to or date(today.year, 12, 31)
    if last < first:
        raise business_rule("PERIOD_INVALID", "The period ends before it starts")
    return first, last


async def _send(
    session: AsyncSession,
    ctx: RequestContext,
    actor: Principal,
    report: ListReport,
    format: Literal["json", "pdf", "xlsx"],
    params: dict[str, Any],
) -> Any:
    if format == "json":
        return report
    if format == "pdf":
        content, media_type = render.list_pdf(report), PDF
    else:
        content, media_type = render.list_xlsx(report), XLSX
    audit.record(
        session,
        ctx,
        action="EXPORT",
        entity_type="report",
        user_id=actor.user_id,
        after={**params, "format": format},
    )
    await session.commit()
    return attachment(content, media_type, render.list_filename(report, format))


@router.get("/leadership", response_model=ListReport, responses=LIST_RESPONSES)
async def leadership_list(
    session: SessionDep,
    ctx: ContextDep,
    actor: PrincipalDep,
    term_id: int | None = None,
    format: Literal["json", "pdf", "xlsx"] = "json",
) -> Any:
    """Leadership list for a term, the current one by default (BR-RPT-10). Everyone
    signed in reads who leads (BR-DEP-04); no phone numbers here."""
    if term_id is not None:
        term = await leadership.require_term(session, term_id)
    else:
        found = await leadership.current_term(session)
        if found is None:
            raise not_found("TERM_NOT_FOUND", "There is no current leadership term")
        term = found
    report = await registers.leadership_list(session, actor, term, church_today())
    return await _send(
        session, ctx, actor, report, format, {"report": "leadership", "term_id": term.id}
    )


@router.get("/membership", response_model=ListReport, responses=LIST_RESPONSES)
async def membership(
    session: SessionDep,
    ctx: ContextDep,
    actor: ReadMembers,
    type: registers.MembershipType,
    date_from: date | None = None,
    date_to: date | None = None,
    status: MembershipStatus = MembershipStatus.ACTIVE,
    format: Literal["json", "pdf", "xlsx"] = "json",
) -> Any:
    """Membership reports (BR-RPT-09): the register (one status, active by default),
    statistics, transfers completed, baptisms and deaths in a period (this year by
    default). Whole-church member readers only."""
    today = church_today()
    first, last = _period(date_from, date_to, today)
    report = await registers.membership(session, type, first, last, status, today)
    params = {"report": f"membership-{type}", "date_from": str(first), "date_to": str(last)}
    if type == "register":
        params = {"report": "membership-register", "status": status.value}
    return await _send(session, ctx, actor, report, format, params)


@router.get("/assets", response_model=ListReport, responses=LIST_RESPONSES)
async def asset_report(
    session: SessionDep,
    ctx: ContextDep,
    actor: ReadAssets,
    type: registers.AssetReportType,
    category_id: int | None = None,
    department_id: int | None = None,
    status: Annotated[list[AssetStatus] | None, Query()] = None,
    date_from: date | None = None,
    date_to: date | None = None,
    format: Literal["json", "pdf", "xlsx"] = "json",
) -> Any:
    """Asset reports (BR-RPT-11, BR-AST-07): the register with totals by category and
    department; expiring and expired; disposals completed in a period (this year by
    default). Each within the reader's scope, as the register screen."""
    today = church_today()
    first, last = _period(date_from, date_to, today)
    where = assets.AssetFilter(
        category_id=category_id, department_id=department_id, statuses=status or ()
    )
    report = await registers.asset_report(session, actor, type, where, first, last, today)
    params: dict[str, Any] = {"report": f"assets-{type}"}
    if type == "disposed":
        params |= {"date_from": str(first), "date_to": str(last)}
    return await _send(session, ctx, actor, report, format, params)


@router.get("/giving-statement", response_model=ListReport, responses=LIST_RESPONSES)
async def giving_statement(
    session: SessionDep,
    ctx: ContextDep,
    actor: ReadGiving,
    member_id: int | None = None,
    household_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    format: Literal["json", "pdf", "xlsx"] = "json",
) -> Any:
    """Member giving statement (BR-RPT-06): what one member, or one household and its
    members, gave in a period (this year by default), by kind of giving and receipt by
    receipt. Confidential: `giving.read` without a department limit (pastor, treasurer,
    assistant treasurer, auditor). Every look at it is audited, not only the downloads."""
    if (member_id is None) == (household_id is None):
        raise business_rule("GIVER_REQUIRED", "Give either member_id or household_id")
    today = church_today()
    first, last = _period(date_from, date_to, today)
    report = await giving.giving_statement(
        session,
        member_id=member_id,
        household_id=household_id,
        date_from=first,
        date_to=last,
        today=today,
    )
    params: dict[str, Any] = {
        "report": "giving-statement",
        "member_id": member_id,
        "household_id": household_id,
        "date_from": str(first),
        "date_to": str(last),
    }
    if format == "json":
        # Reading someone's giving on screen is as sensitive as downloading it.
        audit.record(
            session,
            ctx,
            action="VIEW",
            entity_type="report",
            user_id=actor.user_id,
            after=params,
        )
        await session.commit()
    return await _send(session, ctx, actor, report, format, params)


@router.get("/my-giving", response_model=ListReport, responses=LIST_RESPONSES)
async def my_giving(
    session: SessionDep,
    ctx: ContextDep,
    actor: OwnGiving,
    date_from: date | None = None,
    date_to: date | None = None,
    format: Literal["json", "pdf", "xlsx"] = "json",
) -> Any:
    """A member's own giving statement (BRS §8.3 Q3): the statement of the member the
    signed-in account is linked to, nobody else's; this year by default. Downloads are
    audited as every export is."""
    member_id = actor.user.member_id
    if member_id is None:
        raise not_found("NO_MEMBER_LINKED", "This account is not linked to a member")
    today = church_today()
    first, last = _period(date_from, date_to, today)
    report = await giving.giving_statement(
        session,
        member_id=member_id,
        household_id=None,
        date_from=first,
        date_to=last,
        today=today,
        own=True,
    )
    params = {
        "report": "my-giving",
        "member_id": member_id,
        "date_from": str(first),
        "date_to": str(last),
    }
    return await _send(session, ctx, actor, report, format, params)
