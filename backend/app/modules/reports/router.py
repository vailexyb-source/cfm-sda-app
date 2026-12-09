"""/reports (System Design API catalog). Each report is JSON for the screen, or a PDF or
Excel file with ?format=pdf|xlsx; file downloads are written to the audit log
(Security §6: every PDF and Excel export).

Taarifa ya Mwezi covers the whole church, so a department-limited reports.financial
grant (department leaders) is not enough for it.
"""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query

from app.core import audit
from app.core.exports import PDF, XLSX, attachment
from app.modules.auth.dependencies import ContextDep, SessionDep, require_unscoped
from app.modules.reports import render, service
from app.modules.reports.schemas import MonthlyConferenceReport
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
