"""/baptism-events and /baptism-records (BR-BAP-01..05).

The clerk (baptisms.manage) records baptisms and prints certificates. Whole-church member
readers (pastor, elders, auditor) read them: a baptism is part of a member's record.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.core import audit
from app.core.clock import church_today
from app.core.errors import forbidden, not_found
from app.core.exports import PDF, attachment, html_to_pdf, render_html
from app.modules.auth.dependencies import ContextDep, PrincipalDep, SessionDep, require
from app.modules.baptisms import service
from app.modules.baptisms.models import BaptismEvent
from app.modules.baptisms.schemas import (
    BaptismRecordOut,
    CandidateAdd,
    EventCreate,
    EventOut,
    EventSummary,
    EventUpdate,
)
from app.modules.baptisms.service import RecordFilter
from app.modules.church.models import ChurchProfile
from app.modules.leadership.service import current_office_holders
from app.modules.users.repository import Principal

events_router = APIRouter(prefix="/baptism-events", tags=["baptisms"])
records_router = APIRouter(prefix="/baptism-records", tags=["baptisms"])


async def _reader(principal: PrincipalDep) -> Principal:
    whole_church_reader = (
        principal.has("members.read") and principal.department_scope("members.read") is None
    )
    if not (principal.has(service.MANAGE) or whole_church_reader):
        raise forbidden()
    return principal


Read = Annotated[Principal, Depends(_reader)]
Manage = Annotated[Principal, Depends(require(service.MANAGE))]


async def _done(
    session: SessionDep, ctx: ContextDep, actor: Principal, event: BaptismEvent, action: str
) -> EventOut:
    await session.flush()
    audit.record(
        session,
        ctx,
        action=action,
        entity_type="baptism_event",
        entity_id=event.id,
        user_id=actor.user_id,
        after=service.event_snapshot(event),
    )
    await session.commit()
    return await service.one(session, actor, event.id)


@events_router.get("")
async def list_events(
    session: SessionDep,
    actor: Read,
    date_from: date | None = None,
    date_to: date | None = None,
) -> list[EventSummary]:
    """Newest first, with how many were baptized at each: a period's total is their sum
    (BR-BAP-05)."""
    return await service.summaries(session, date_from, date_to)


@events_router.get("/{event_id}")
async def get_event(event_id: int, session: SessionDep, actor: Read) -> EventOut:
    return await service.one(session, actor, event_id)


@events_router.post("", status_code=201)
async def create_event(
    body: EventCreate, session: SessionDep, ctx: ContextDep, actor: Manage
) -> EventOut:
    event = await service.create_event(session, body, actor.user_id, church_today())
    return await _done(session, ctx, actor, event, "CREATE")


@events_router.patch("/{event_id}")
async def update_event(
    event_id: int, body: EventUpdate, session: SessionDep, ctx: ContextDep, actor: Manage
) -> EventOut:
    event = await service.require_event(session, event_id, lock=True)
    await service.update_event(session, event, body, actor.user_id, church_today())
    return await _done(session, ctx, actor, event, "UPDATE")


@events_router.post("/{event_id}/candidates", status_code=201)
async def add_candidate(
    event_id: int, body: CandidateAdd, session: SessionDep, ctx: ContextDep, actor: Manage
) -> EventOut:
    """A new person (registered as a member joined by baptism) or a record that exists;
    each gets a certificate number."""
    event = await service.require_event(session, event_id, lock=True)
    record = await service.add_candidate(session, ctx, actor, event, body, church_today())
    out = (await service.records(session, RecordFilter(record_id=record.id)))[0]
    audit.record(
        session,
        ctx,
        action="CREATE",
        entity_type="baptism_record",
        entity_id=record.id,
        user_id=actor.user_id,
        after=out.model_dump(mode="json", exclude={"created_at"}),
    )
    await session.commit()
    return await service.one(session, actor, event.id)


@records_router.get("")
async def list_records(session: SessionDep, actor: Read, member_id: int) -> list[BaptismRecordOut]:
    """A member's baptism here (at most one)."""
    return await service.records(session, RecordFilter(member_id=member_id))


@records_router.get(
    "/{record_id}/certificate.pdf",
    response_class=Response,
    responses={200: {"content": {PDF: {}}, "description": "Cheti cha Ubatizo"}},
)
async def certificate(
    record_id: int, session: SessionDep, ctx: ContextDep, actor: Manage
) -> Response:
    """BR-BAP-04: the baptism certificate."""
    found = await service.records(session, RecordFilter(record_id=record_id))
    profile = await session.get(ChurchProfile, 1)
    if not found:
        raise not_found("BAPTISM_RECORD_NOT_FOUND", "Baptism record not found")
    if profile is None:
        raise not_found("CHURCH_NOT_FOUND", "Church details missing")
    record = found[0]
    clerks = await current_office_holders(session, "CLERK")
    html = render_html(
        "certificates/baptism.html",
        record=record,
        profile=profile,
        clerk=clerks[0] if clerks else None,
    )
    content = html_to_pdf(html)
    audit.record(
        session,
        ctx,
        action="EXPORT",
        entity_type="baptism_record",
        entity_id=record.id,
        user_id=actor.user_id,
        after={"document": "baptism-certificate", "certificate_no": record.certificate_no},
    )
    await session.commit()
    return attachment(content, PDF, f"cheti-cha-ubatizo-{record.certificate_no}.pdf")
