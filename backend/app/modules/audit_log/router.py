"""GET /audit-logs (audit.read: ADMIN, PASTOR, AUDITOR). Read-only, newest first.

The screen filters by who, what was done, to which record and between which days (days
in the church's time zone; the log is stored in UTC). The same filters download the log
as Excel, at most EXPORT_LIMIT entries, and the download is itself audited (Security §6).
"""

import json
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response
from openpyxl import Workbook
from openpyxl.styles import Font
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.clock import church_today, church_zone
from app.core.errors import business_rule
from app.core.exports import XLSX, attachment, workbook_bytes
from app.core.models import AuditLog
from app.modules.auth.dependencies import ContextDep, SessionDep, require
from app.modules.users.models import User
from app.modules.users.repository import Principal

router = APIRouter(tags=["audit"])
ReadAudit = Annotated[Principal, Depends(require("audit.read"))]
EXPORT_LIMIT = 10_000


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    occurred_at: datetime
    user_id: int | None
    user_name: str | None = None
    username: str | None = None
    action: str
    entity_type: str
    entity_id: str | None
    before_data: dict[str, Any] | None
    after_data: dict[str, Any] | None
    ip_address: str | None
    user_agent: str | None = None
    request_id: str | None


class AuditLogPage(BaseModel):
    items: list[AuditLogOut]
    total: int
    page: int
    page_size: int


class AuditUser(BaseModel):
    id: int
    full_name: str
    username: str


class AuditFacets(BaseModel):
    """What the log holds, for the screen's filter lists (readers of the log need not be
    able to list users: the pastor and the auditor cannot)."""

    actions: list[str]
    entity_types: list[str]
    users: list[AuditUser]


@dataclass(frozen=True)
class AuditFilters:
    entity_type: str | None
    entity_id: str | None
    user_id: int | None
    action: str | None
    since: datetime | None
    until: datetime | None
    date_from: date | None
    date_to: date | None

    def apply[*Ts](self, query: Select[*Ts]) -> Select[*Ts]:
        if self.entity_type:
            query = query.where(AuditLog.entity_type == self.entity_type)
        if self.entity_id:
            query = query.where(AuditLog.entity_id == self.entity_id)
        if self.user_id is not None:
            query = query.where(AuditLog.user_id == self.user_id)
        if self.action:
            query = query.where(AuditLog.action == self.action.upper())
        if self.since:
            query = query.where(AuditLog.occurred_at >= self.since)
        if self.until:
            query = query.where(AuditLog.occurred_at < self.until)
        if self.date_from:
            query = query.where(AuditLog.occurred_at >= _utc_start(self.date_from))
        if self.date_to:
            query = query.where(AuditLog.occurred_at < _utc_start(self.date_to + timedelta(1)))
        return query


def _utc_start(day: date) -> datetime:
    """Midnight of a church day, as the naive UTC time the log is stored in."""
    local = datetime.combine(day, time(), tzinfo=church_zone())
    return local.astimezone(UTC).replace(tzinfo=None)


def audit_filters(
    entity_type: Annotated[str | None, Query(max_length=60)] = None,
    entity_id: Annotated[str | None, Query(max_length=40)] = None,
    user_id: int | None = None,
    action: Annotated[str | None, Query(max_length=40)] = None,
    since: datetime | None = None,
    until: datetime | None = None,
    date_from: Annotated[date | None, Query(description="From this church day")] = None,
    date_to: Annotated[date | None, Query(description="To this church day, included")] = None,
) -> AuditFilters:
    if date_from and date_to and date_to < date_from:
        raise business_rule("PERIOD_INVALID", "The period ends before it starts")
    return AuditFilters(entity_type, entity_id, user_id, action, since, until, date_from, date_to)


FiltersDep = Annotated[AuditFilters, Depends(audit_filters)]


async def _entries(
    session: AsyncSession, filters: FiltersDep, offset: int, limit: int
) -> list[AuditLogOut]:
    rows = await session.execute(
        filters.apply(select(AuditLog, User.full_name, User.username))
        .outerjoin(User, User.id == AuditLog.user_id)
        .order_by(AuditLog.id.desc())
        .offset(offset)
        .limit(limit)
    )
    out = []
    for entry, name, username in rows:
        item = AuditLogOut.model_validate(entry)
        item.user_name, item.username = name, username
        out.append(item)
    return out


@router.get("/audit-logs")
async def list_audit_logs(
    session: SessionDep,
    _: ReadAudit,
    filters: FiltersDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> AuditLogPage:
    """Newest first, with the name of who did it."""
    query = filters.apply(select(AuditLog.id))
    total = (await session.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    items = await _entries(session, filters, (page - 1) * page_size, page_size)
    return AuditLogPage(items=items, total=int(total), page=page, page_size=page_size)


@router.get("/audit-logs/facets")
async def audit_facets(session: SessionDep, _: ReadAudit) -> AuditFacets:
    """The actions and record types that appear in the log."""
    actions = await session.scalars(select(AuditLog.action).distinct().order_by(AuditLog.action))
    types = await session.scalars(
        select(AuditLog.entity_type).distinct().order_by(AuditLog.entity_type)
    )
    users = await session.execute(
        select(User.id, User.full_name, User.username)
        .where(User.id.in_(select(AuditLog.user_id).distinct()))
        .order_by(User.full_name)
    )
    return AuditFacets(
        actions=list(actions),
        entity_types=list(types),
        users=[AuditUser(id=i, full_name=n, username=u) for i, n, u in users],
    )


def _text(data: dict[str, Any] | None) -> str | None:
    return None if data is None else json.dumps(data, ensure_ascii=False, default=str)


@router.get(
    "/audit-logs/export",
    response_class=Response,
    responses={200: {"content": {XLSX: {}}, "description": "Excel workbook"}},
)
async def export_audit_logs(
    session: SessionDep, ctx: ContextDep, actor: ReadAudit, filters: FiltersDep
) -> Response:
    """The filtered log as Excel, newest first, at most 10,000 entries (narrow the
    filters for more). Times are in the church's time zone."""
    total = (
        await session.execute(
            select(func.count()).select_from(filters.apply(select(AuditLog.id)).subquery())
        )
    ).scalar_one()
    if total > EXPORT_LIMIT:
        raise business_rule(
            "EXPORT_TOO_LARGE",
            f"{total} entries match; narrow the filters to {EXPORT_LIMIT} or fewer",
            extra={"total": int(total), "limit": EXPORT_LIMIT},
        )
    entries = await _entries(session, filters, 0, EXPORT_LIMIT)
    zone = church_zone()
    workbook = Workbook()
    sheet = workbook.active
    if sheet is None:  # a new workbook always has one sheet
        raise RuntimeError("openpyxl created a workbook without a sheet")
    sheet.title = "Audit log"
    sheet.append(
        [
            "Time",
            "User",
            "Username",
            "Action",
            "Record",
            "Record id",
            "Before",
            "After",
            "IP address",
            "Request id",
        ]
    )
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for e in entries:
        local = e.occurred_at.replace(tzinfo=UTC).astimezone(zone).replace(tzinfo=None)
        sheet.append(
            [
                local,
                e.user_name,
                e.username,
                e.action,
                e.entity_type,
                e.entity_id,
                _text(e.before_data),
                _text(e.after_data),
                e.ip_address,
                e.request_id,
            ]
        )
        sheet.cell(sheet.max_row, 1).number_format = "DD/MM/YYYY HH:MM:SS"
    for letter, width in zip("ABCDEFGHIJ", (20, 24, 16, 16, 18, 10, 50, 50, 16, 38), strict=True):
        sheet.column_dimensions[letter].width = width
    params = {k: (str(v) if v is not None else None) for k, v in filters.__dict__.items()}
    audit.record(
        session,
        ctx,
        action="EXPORT",
        entity_type="audit_log",
        user_id=actor.user_id,
        after={**{k: v for k, v in params.items() if v is not None}, "rows": len(entries)},
    )
    await session.commit()
    return attachment(workbook_bytes(workbook), XLSX, f"audit-log-{church_today()}.xlsx")
