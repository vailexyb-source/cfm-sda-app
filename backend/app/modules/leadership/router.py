"""Positions, leadership terms and appointments (BR-DEP-02..08).

Anyone signed in reads who leads what (names and positions, no contact details; a
department's current leaders carry phone numbers for member readers only). The clerk
(leadership.manage) keeps positions, terms and appointments.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select

from app.core import audit
from app.core.clock import church_today
from app.core.errors import business_rule, not_found
from app.modules.auth.dependencies import ContextDep, PrincipalDep, SessionDep, require
from app.modules.departments.models import Department
from app.modules.leadership import service
from app.modules.leadership.models import LeadershipTerm
from app.modules.leadership.schemas import (
    AppointmentCreate,
    AppointmentEnd,
    AppointmentOut,
    CopyResult,
    CurrentLeader,
    PositionCreate,
    PositionOut,
    PositionUpdate,
    TermCreate,
    TermDetail,
    TermOut,
    TermUpdate,
)
from app.modules.leadership.service import HistoryFilter
from app.modules.users.repository import Principal

router = APIRouter(tags=["leadership"])

Manage = Annotated[Principal, Depends(require(service.MANAGE))]


def _record(
    session: SessionDep,
    ctx: ContextDep,
    actor: Principal,
    action: str,
    entity_type: str,
    entity_id: int,
    after: dict[str, Any] | None,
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


def _snapshot(detail: TermDetail) -> dict[str, Any]:
    return detail.model_dump(mode="json", exclude={"allowed", "appointments"})


def _appt(out: AppointmentOut) -> dict[str, Any]:
    return out.model_dump(mode="json", exclude={"allowed"})


# --- Positions -------------------------------------------------------------------------


@router.get("/positions")
async def list_positions(
    session: SessionDep,
    _: PrincipalDep,
    include_inactive: bool = False,
    department_id: int | None = None,
    church_offices: bool = False,
) -> list[PositionOut]:
    """church_offices=true: only the offices with no department (Head Elder, Treasurer …)."""
    return await service.position_outs(
        session,
        include_inactive=include_inactive,
        department_id=department_id,
        church_offices=church_offices,
    )


@router.post("/positions", status_code=201)
async def create_position(
    body: PositionCreate, session: SessionDep, ctx: ContextDep, actor: Manage
) -> PositionOut:
    position = await service.create_position(session, body)
    out = await service.position_out(session, position)
    _record(session, ctx, actor, "CREATE", "position", position.id, out.model_dump())
    await session.commit()
    return out


@router.patch("/positions/{position_id}")
async def update_position(
    position_id: int, body: PositionUpdate, session: SessionDep, ctx: ContextDep, actor: Manage
) -> PositionOut:
    position = await service.require_position(session, position_id)
    before = (await service.position_out(session, position)).model_dump()
    await service.update_position(session, position, body)
    out = await service.position_out(session, position)
    _record(session, ctx, actor, "UPDATE", "position", position.id, out.model_dump(), before)
    await session.commit()
    return out


# --- Terms -----------------------------------------------------------------------------


@router.get("/leadership-terms")
async def list_terms(session: SessionDep, actor: PrincipalDep) -> list[TermOut]:
    terms = list(
        (
            await session.execute(select(LeadershipTerm).order_by(LeadershipTerm.term_year.desc()))
        ).scalars()
    )
    return await service.term_outs(session, actor, terms)


@router.get("/leadership-terms/current")
async def get_current_term(session: SessionDep, actor: PrincipalDep) -> TermDetail:
    term = await service.current_term(session)
    if term is None:
        raise not_found("NO_CURRENT_TERM", "No leadership term is current")
    return await service.term_detail(session, actor, term)


@router.get("/leadership-terms/{term_id}")
async def get_term(term_id: int, session: SessionDep, actor: PrincipalDep) -> TermDetail:
    return await service.term_detail(session, actor, await service.require_term(session, term_id))


@router.post("/leadership-terms", status_code=201)
async def create_term(
    body: TermCreate, session: SessionDep, ctx: ContextDep, actor: Manage
) -> TermDetail:
    term = await service.create_term(session, body)
    out = await service.term_detail(session, actor, term)
    _record(session, ctx, actor, "CREATE", "leadership_term", term.id, _snapshot(out))
    await session.commit()
    return out


@router.patch("/leadership-terms/{term_id}")
async def update_term(
    term_id: int, body: TermUpdate, session: SessionDep, ctx: ContextDep, actor: Manage
) -> TermDetail:
    term = await service.require_term(session, term_id, lock=True)
    before = _snapshot(await service.term_detail(session, actor, term))
    await service.update_term(session, term, body)
    await session.flush()
    out = await service.term_detail(session, actor, term)
    _record(session, ctx, actor, "UPDATE", "leadership_term", term.id, _snapshot(out), before)
    await session.commit()
    return out


@router.post("/leadership-terms/{term_id}/activate")
async def activate_term(
    term_id: int, session: SessionDep, ctx: ContextDep, actor: Manage
) -> TermDetail:
    """Makes a draft the current term. The term current until then closes the day before
    the new one starts, and its leaders' service ends."""
    term = await service.require_term(session, term_id, lock=True)
    closed = await service.activate_term(session, term, church_today())
    if closed is not None:
        _record(session, ctx, actor, "CLOSE", "leadership_term", closed, {"status": "CLOSED"})
    out = await service.term_detail(session, actor, term)
    _record(session, ctx, actor, "ACTIVATE", "leadership_term", term.id, _snapshot(out))
    await session.commit()
    return out


@router.post("/leadership-terms/{term_id}/close")
async def close_term(
    term_id: int, session: SessionDep, ctx: ContextDep, actor: Manage
) -> TermDetail:
    term = await service.require_term(session, term_id, lock=True)
    await service.close_term(session, term, church_today())
    await session.flush()
    out = await service.term_detail(session, actor, term)
    _record(session, ctx, actor, "CLOSE", "leadership_term", term.id, _snapshot(out))
    await session.commit()
    return out


@router.post("/leadership-terms/{term_id}/copy-from/{source_id}")
async def copy_term(
    term_id: int, source_id: int, session: SessionDep, ctx: ContextDep, actor: Manage
) -> CopyResult:
    """Fills an empty draft with another term's leaders (BR-DEP-06). Members no longer
    active and positions no longer used are left out and listed in `skipped`."""
    term = await service.require_term(session, term_id, lock=True)
    skipped = await service.copy_term(session, term, source_id, actor.user_id)
    out = await service.term_detail(session, actor, term)
    _record(
        session,
        ctx,
        actor,
        "UPDATE",
        "leadership_term",
        term.id,
        {"copied_from": source_id, "appointments": len(out.appointments)},
    )
    await session.commit()
    return CopyResult(term=out, skipped=skipped)


# --- Appointments ----------------------------------------------------------------------


@router.get("/leadership-terms/{term_id}/appointments")
async def list_appointments(
    term_id: int, session: SessionDep, actor: PrincipalDep
) -> list[AppointmentOut]:
    await service.require_term(session, term_id)
    return await service.appointment_outs(session, actor, HistoryFilter(term_id=term_id))


async def _one(session: SessionDep, actor: Principal, appointment_id: int) -> AppointmentOut:
    outs = await service.appointment_outs(
        session, actor, HistoryFilter(appointment_id=appointment_id)
    )
    if not outs:
        raise not_found("APPOINTMENT_NOT_FOUND", "Appointment not found")
    return outs[0]


@router.post("/leadership-terms/{term_id}/appointments", status_code=201)
async def create_appointment(
    term_id: int, body: AppointmentCreate, session: SessionDep, ctx: ContextDep, actor: Manage
) -> AppointmentOut:
    term = await service.require_term(session, term_id, lock=True)
    appointment = await service.appoint(session, term, body, actor.user_id, church_today())
    out = await _one(session, actor, appointment.id)
    _record(session, ctx, actor, "CREATE", "leader_appointment", appointment.id, _appt(out))
    await session.commit()
    return out


@router.post("/appointments/{appointment_id}/end")
async def end_appointment(
    appointment_id: int,
    body: AppointmentEnd,
    session: SessionDep,
    ctx: ContextDep,
    actor: Manage,
) -> list[AppointmentOut]:
    """A resignation or a replacement (BR-DEP-05). Returns the ended appointment and, for
    a replacement, the new one."""
    appointment = await service.require_appointment(session, appointment_id)
    before = _appt(await _one(session, actor, appointment.id))
    successor = await service.end_appointment(
        session, appointment, body, actor.user_id, church_today()
    )
    ended = await _one(session, actor, appointment.id)
    _record(
        session, ctx, actor, "UPDATE", "leader_appointment", appointment.id, _appt(ended), before
    )
    outs = [ended]
    if successor is not None:
        new = await _one(session, actor, successor.id)
        _record(session, ctx, actor, "CREATE", "leader_appointment", successor.id, _appt(new))
        outs.append(new)
    await session.commit()
    return outs


@router.delete("/appointments/{appointment_id}", status_code=204)
async def remove_appointment(
    appointment_id: int, session: SessionDep, ctx: ContextDep, actor: Manage
) -> Response:
    """Only in a draft term (a mistake while preparing it)."""
    appointment = await service.require_appointment(session, appointment_id)
    before = _appt(await _one(session, actor, appointment.id))
    await service.remove_appointment(session, appointment)
    _record(session, ctx, actor, "DELETE", "leader_appointment", appointment_id, None, before)
    await session.commit()
    return Response(status_code=204)


# --- Who leads -------------------------------------------------------------------------


@router.get("/departments/{department_id}/leaders")
async def department_leaders(
    department_id: int, session: SessionDep, actor: PrincipalDep
) -> list[CurrentLeader]:
    """The department's leaders in the current term (empty when no term is current)."""
    if await session.get(Department, department_id) is None:
        raise not_found("DEPARTMENT_NOT_FOUND", "Department not found")
    return await service.current_leaders(session, actor, department_id)


@router.get("/leadership-history")
async def leadership_history(
    session: SessionDep,
    actor: PrincipalDep,
    member_id: int | None = None,
    department_id: int | None = None,
    church_offices: bool = False,
) -> list[AppointmentOut]:
    """BR-DEP-07: every appointment of a member, of a department, or of the church
    offices, newest term first."""
    if member_id is None and department_id is None and not church_offices:
        raise business_rule(
            "HISTORY_FILTER_REQUIRED", "Name a member, a department or the church offices"
        )
    return await service.appointment_outs(
        session,
        actor,
        HistoryFilter(
            member_id=member_id, department_id=department_id, church_offices=church_offices
        ),
    )
