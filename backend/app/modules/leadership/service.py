"""Leadership terms, positions and appointments (BR-DEP-02..08, BRL-09, BRL-12).

The clerk prepares next year's term as a DRAFT (often by copying this year's leaders,
BR-DEP-06), then activates it: the term that was current closes and its leaders' service
ends. Only one term is current. In the current term a leader who leaves is not deleted:
the appointment ends as RESIGNED or REPLACED with a date and a reason, and a replacement
starts the next day (BR-DEP-05). Only active members are appointed (BR-DEP-08).
"""

from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import column, func, select, table
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import business_rule, conflict, not_found
from app.modules.church.models import ChurchProfile
from app.modules.departments.models import Department
from app.modules.leadership.models import (
    AppointmentStatus,
    LeaderAppointment,
    LeadershipTerm,
    Position,
    TermStatus,
)
from app.modules.leadership.schemas import (
    AppointmentAction,
    AppointmentCreate,
    AppointmentEnd,
    AppointmentOut,
    CurrentLeader,
    PositionCreate,
    PositionOut,
    PositionUpdate,
    Skipped,
    TermAction,
    TermCreate,
    TermDetail,
    TermOut,
    TermUpdate,
)
from app.modules.members.models import Member, MembershipStatus
from app.modules.members.repository import full_name
from app.modules.users.repository import Principal

MANAGE = "leadership.manage"
OPEN = (TermStatus.DRAFT, TermStatus.CURRENT)

# The positions every department gets (Database Design §5.3): code, Kiswahili, English,
# is head, max holders, order. Migration 0014 seeded the same for the departments then.
DEPARTMENT_POSITIONS = [
    ("LEADER", "Kiongozi", "Leader", True, 1, 1),
    ("ASSISTANT", "Msaidizi", "Assistant", False, None, 2),
    ("SECRETARY", "Katibu", "Secretary", False, 1, 3),
]


def add_department_positions(session: AsyncSession, department_id: int) -> None:
    """A new department gets its leader, assistant and secretary positions."""
    for code, sw, en, head, most, order in DEPARTMENT_POSITIONS:
        session.add(
            Position(
                department_id=department_id,
                code=code,
                title_sw=sw,
                title_en=en,
                is_head=head,
                max_holders=most,
                display_order=order,
            )
        )


# --- Positions -------------------------------------------------------------------------


async def position_outs(
    session: AsyncSession,
    *,
    include_inactive: bool = False,
    department_id: int | None = None,
    church_offices: bool = False,
) -> list[PositionOut]:
    query = (
        select(Position, Department)
        .outerjoin(Department, Department.id == Position.department_id)
        # Church offices first, then departments in their usual order.
        .order_by(
            Position.department_id.is_not(None),
            Department.display_order,
            Department.name_sw,
            Position.display_order,
            Position.id,
        )
    )
    if not include_inactive:
        query = query.where(Position.is_active.is_(True))
    if church_offices:
        query = query.where(Position.department_id.is_(None))
    elif department_id is not None:
        query = query.where(Position.department_id == department_id)
    return [_position_out(p, d) for p, d in (await session.execute(query)).all()]


def _position_out(p: Position, d: Department | None) -> PositionOut:
    return PositionOut(
        id=p.id,
        department_id=p.department_id,
        department_code=d.code if d else None,
        department_name_sw=d.name_sw if d else None,
        department_name_en=d.name_en if d else None,
        code=p.code,
        title_sw=p.title_sw,
        title_en=p.title_en,
        is_head=p.is_head,
        max_holders=p.max_holders,
        display_order=p.display_order,
        is_active=p.is_active,
    )


async def position_out(session: AsyncSession, position: Position) -> PositionOut:
    department = (
        await session.get(Department, position.department_id) if position.department_id else None
    )
    return _position_out(position, department)


async def require_position(session: AsyncSession, position_id: int) -> Position:
    position = await session.get(Position, position_id)
    if position is None:
        raise not_found("POSITION_NOT_FOUND", "Position not found")
    return position


async def create_position(session: AsyncSession, data: PositionCreate) -> Position:
    if data.department_id is not None and await session.get(Department, data.department_id) is None:
        raise business_rule("DEPARTMENT_NOT_FOUND", "The department does not exist")
    if data.is_head and await session.scalar(
        select(Position.id).where(
            Position.department_id == data.department_id, Position.is_head.is_(True)
        )
    ):
        raise conflict("DEPARTMENT_HAS_HEAD", "The department already has a head position")
    position = Position(**data.model_dump())
    session.add(position)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise conflict("POSITION_CODE_TAKEN", "This position code is used there") from exc
    await session.refresh(position)
    return position


async def update_position(session: AsyncSession, position: Position, data: PositionUpdate) -> None:
    changes = data.model_dump(exclude_unset=True)
    if "max_holders" in changes:
        most = changes["max_holders"]
        if position.is_head and most != 1:
            raise business_rule("HEAD_HAS_ONE_HOLDER", "The head position has one holder")
        if most is not None:
            busiest = await session.scalar(
                select(func.count())
                .select_from(LeaderAppointment)
                .join(LeadershipTerm, LeadershipTerm.id == LeaderAppointment.term_id)
                .where(
                    LeaderAppointment.position_id == position.id,
                    LeaderAppointment.status == AppointmentStatus.ACTIVE,
                    LeadershipTerm.status.in_(OPEN),
                )
                .group_by(LeaderAppointment.term_id)
                .order_by(func.count().desc())
                .limit(1)
            )
            if busiest and busiest > most:
                raise business_rule(
                    "POSITION_HAS_MORE_HOLDERS",
                    "More members hold this position now than the new limit",
                    extra={"holders": busiest},
                )
    for field, value in changes.items():
        if value is None and field != "max_holders":
            continue  # only the limit can be cleared (no limit)
        setattr(position, field, value)


# --- Terms -----------------------------------------------------------------------------


async def require_term(
    session: AsyncSession, term_id: int, *, lock: bool = False
) -> LeadershipTerm:
    query = select(LeadershipTerm).where(LeadershipTerm.id == term_id)
    if lock:
        query = query.with_for_update()
    term = (await session.execute(query)).scalar_one_or_none()
    if term is None:
        raise not_found("TERM_NOT_FOUND", "Leadership term not found")
    return term


async def current_term(session: AsyncSession, *, lock: bool = False) -> LeadershipTerm | None:
    query = select(LeadershipTerm).where(LeadershipTerm.status == TermStatus.CURRENT)
    if lock:
        query = query.with_for_update()
    return (await session.execute(query)).scalar_one_or_none()


async def _year_free(session: AsyncSession, year: int, term_id: int | None = None) -> None:
    query = select(LeadershipTerm.id).where(LeadershipTerm.term_year == year)
    if term_id is not None:
        query = query.where(LeadershipTerm.id != term_id)
    if await session.scalar(query):
        raise conflict("TERM_YEAR_TAKEN", "There is already a term for this year")


async def create_term(session: AsyncSession, data: TermCreate) -> LeadershipTerm:
    await _year_free(session, data.term_year)
    term = LeadershipTerm(**data.model_dump())
    session.add(term)
    try:
        await session.flush()
    except IntegrityError as exc:  # a parallel request took the year
        await session.rollback()
        raise conflict("TERM_YEAR_TAKEN", "There is already a term for this year") from exc
    await session.refresh(term)
    return term


async def update_term(session: AsyncSession, term: LeadershipTerm, data: TermUpdate) -> None:
    changes = data.model_dump(exclude_unset=True)
    if term.status == TermStatus.CLOSED:
        raise conflict("TERM_CLOSED", "A closed term cannot be changed")
    fixed = {"term_year", "start_date", "end_date"} & {
        k for k, v in changes.items() if v is not None
    }
    if term.status == TermStatus.CURRENT and fixed:
        raise conflict(
            "TERM_NOT_DRAFT", "Only the election date and board minute of the current term change"
        )
    if changes.get("term_year") is not None:
        await _year_free(session, changes["term_year"], term.id)
    start = changes.get("start_date") or term.start_date
    end = changes.get("end_date") or term.end_date
    if end <= start:
        raise business_rule("TERM_DATES", "The term must end after it starts")
    if fixed and await session.scalar(
        select(func.count())
        .select_from(LeaderAppointment)
        .where(
            LeaderAppointment.term_id == term.id,
            (LeaderAppointment.start_date < start) | (LeaderAppointment.start_date > end),
        )
    ):
        raise business_rule(
            "APPOINTMENT_DATE_OUTSIDE_TERM", "Some appointments start outside the new dates"
        )
    for field, value in changes.items():
        if value is None and field in {"term_year", "start_date", "end_date"}:
            continue  # required fields are not cleared
        setattr(term, field, value)


def _closing_day(term: LeadershipTerm, latest: date) -> date:
    return min(term.end_date, latest)


async def _end_all(
    session: AsyncSession, term: LeadershipTerm, last_day: date, reason: str
) -> None:
    """Ends every active appointment of a closing term (never before it started)."""
    rows = await session.execute(
        select(LeaderAppointment).where(
            LeaderAppointment.term_id == term.id,
            LeaderAppointment.status == AppointmentStatus.ACTIVE,
        )
    )
    for appointment in rows.scalars():
        appointment.status = AppointmentStatus.ENDED
        appointment.end_date = max(last_day, appointment.start_date)
        appointment.end_reason = reason


async def close_term(session: AsyncSession, term: LeadershipTerm, today: date) -> None:
    if term.status != TermStatus.CURRENT:
        raise conflict("TERM_NOT_CURRENT", "Only the current term can be closed")
    await _end_all(session, term, _closing_day(term, today), "Term closed")
    term.status = TermStatus.CLOSED


async def activate_term(session: AsyncSession, term: LeadershipTerm, today: date) -> int | None:
    """Makes a draft the current term; the term current until then closes the day before
    it starts. Returns the id of the term that closed, if any."""
    if term.status != TermStatus.DRAFT:
        raise conflict("TERM_NOT_DRAFT", "Only a draft term can be made current")
    previous = await current_term(session, lock=True)
    if previous is not None:
        if term.start_date <= previous.start_date:
            raise business_rule(
                "TERM_STARTS_TOO_EARLY",
                "The new term must start after the current term started",
            )
        await _end_all(
            session,
            previous,
            _closing_day(previous, term.start_date - timedelta(days=1)),
            f"Term {term.term_year} began",
        )
        previous.status = TermStatus.CLOSED
        await session.flush()  # free the one-current key before taking it
    term.status = TermStatus.CURRENT
    await session.flush()
    return previous.id if previous else None


async def copy_term(
    session: AsyncSession, target: LeadershipTerm, source_id: int, actor_id: int
) -> list[Skipped]:
    """BR-DEP-06: fills an empty draft with the leaders of another term as it stood at its
    end (holders who resigned or were replaced are not copied)."""
    if target.status != TermStatus.DRAFT:
        raise conflict("TERM_NOT_DRAFT", "Only a draft term can be filled")
    if source_id == target.id:
        raise business_rule("TERM_COPY_SELF", "A term cannot be copied into itself")
    source = await require_term(session, source_id)
    if await session.scalar(
        select(func.count())
        .select_from(LeaderAppointment)
        .where(LeaderAppointment.term_id == target.id)
    ):
        raise business_rule("TERM_NOT_EMPTY", "The draft already has appointments")
    rows = await session.execute(
        select(LeaderAppointment, Position, Member)
        .join(Position, Position.id == LeaderAppointment.position_id)
        .join(Member, Member.id == LeaderAppointment.member_id)
        .where(
            LeaderAppointment.term_id == source.id,
            LeaderAppointment.status.in_((AppointmentStatus.ACTIVE, AppointmentStatus.ENDED)),
        )
        .order_by(LeaderAppointment.id)
    )
    skipped: list[Skipped] = []
    seen: set[tuple[int, int]] = set()
    for _appointment, position, member in rows.all():
        key = (position.id, member.id)
        if key in seen:
            continue
        seen.add(key)
        reason = (
            "POSITION_INACTIVE"
            if not position.is_active
            else "MEMBER_NOT_ACTIVE"
            if member.membership_status != MembershipStatus.ACTIVE
            else None
        )
        if reason:
            skipped.append(
                Skipped(
                    member_name=full_name(member),
                    title_sw=position.title_sw,
                    title_en=position.title_en,
                    reason=reason,
                )
            )
            continue
        session.add(
            LeaderAppointment(
                term_id=target.id,
                position_id=position.id,
                member_id=member.id,
                start_date=target.start_date,
                board_minute_ref=target.board_minute_ref,
                created_by=actor_id,
            )
        )
    await session.flush()
    return skipped


# --- Appointments ----------------------------------------------------------------------


async def require_appointment(session: AsyncSession, appointment_id: int) -> LeaderAppointment:
    appointment = await session.get(LeaderAppointment, appointment_id)
    if appointment is None:
        raise not_found("APPOINTMENT_NOT_FOUND", "Appointment not found")
    return appointment


async def _active_member(session: AsyncSession, member_id: int) -> Member:
    member = await session.get(Member, member_id)
    if member is None or member.deleted_at is not None:
        raise business_rule("MEMBER_NOT_FOUND", "The member does not exist")
    if member.membership_status != MembershipStatus.ACTIVE:
        raise business_rule("MEMBER_NOT_ACTIVE", "Only active members can be appointed as leaders")
    return member


async def _check_room(
    session: AsyncSession, term: LeadershipTerm, position: Position, member_id: int
) -> None:
    holders = list(
        (
            await session.execute(
                select(LeaderAppointment.member_id).where(
                    LeaderAppointment.term_id == term.id,
                    LeaderAppointment.position_id == position.id,
                    LeaderAppointment.status == AppointmentStatus.ACTIVE,
                )
            )
        ).scalars()
    )
    if member_id in holders:
        raise conflict("ALREADY_APPOINTED", "The member already holds this position in the term")
    if position.max_holders is not None and len(holders) >= position.max_holders:
        raise business_rule(
            "POSITION_FULL",
            "This position has as many holders as it allows",
            extra={"max_holders": position.max_holders},
        )


def _within(term: LeadershipTerm, day: date) -> None:
    if not term.start_date <= day <= term.end_date:
        raise business_rule("APPOINTMENT_DATE_OUTSIDE_TERM", "The date is outside the term's dates")


async def appoint(
    session: AsyncSession,
    term: LeadershipTerm,
    data: AppointmentCreate,
    actor_id: int,
    today: date,
) -> LeaderAppointment:
    """term must be locked by the caller (holders are counted)."""
    if term.status not in OPEN:
        raise conflict("TERM_CLOSED", "A closed term cannot be changed")
    position = await session.get(Position, data.position_id)
    if position is None:
        raise business_rule("POSITION_NOT_FOUND", "The position does not exist")
    if not position.is_active:
        raise business_rule("POSITION_INACTIVE", "The position is no longer used")
    await _active_member(session, data.member_id)
    start = data.start_date or (
        term.start_date
        if term.status == TermStatus.DRAFT
        else min(max(term.start_date, today), term.end_date)
    )
    _within(term, start)
    await _check_room(session, term, position, data.member_id)
    appointment = LeaderAppointment(
        term_id=term.id,
        position_id=position.id,
        member_id=data.member_id,
        start_date=start,
        board_minute_ref=data.board_minute_ref,
        created_by=actor_id,
    )
    session.add(appointment)
    await session.flush()
    return appointment


async def end_appointment(
    session: AsyncSession,
    appointment: LeaderAppointment,
    data: AppointmentEnd,
    actor_id: int,
    today: date,
) -> LeaderAppointment | None:
    """BR-DEP-05. Returns the replacement's appointment, if there is one."""
    term = await require_term(session, appointment.term_id, lock=True)
    if term.status != TermStatus.CURRENT:
        raise conflict(
            "TERM_NOT_CURRENT",
            "Only leaders of the current term step down; in a draft, remove the appointment",
        )
    if appointment.status != AppointmentStatus.ACTIVE:
        raise conflict("APPOINTMENT_NOT_ACTIVE", "This appointment has already ended")
    if data.end_date > today:
        raise business_rule("END_DATE_IN_FUTURE", "The last day cannot be in the future")
    if data.end_date < appointment.start_date:
        raise business_rule("END_BEFORE_START", "The last day is before the appointment began")
    _within(term, data.end_date)
    successor_start = data.end_date + timedelta(days=1)
    if data.replacement_member_id is not None:
        if data.replacement_member_id == appointment.member_id:
            raise business_rule("REPLACEMENT_SAME_MEMBER", "A member cannot replace themselves")
        _within(term, successor_start)
        await _active_member(session, data.replacement_member_id)
    appointment.status = data.status
    appointment.end_date = data.end_date
    appointment.end_reason = data.reason
    if data.board_minute_ref:
        appointment.board_minute_ref = data.board_minute_ref
    await session.flush()
    if data.replacement_member_id is None:
        return None
    position = await require_position(session, appointment.position_id)
    await _check_room(session, term, position, data.replacement_member_id)
    successor = LeaderAppointment(
        term_id=term.id,
        position_id=position.id,
        member_id=data.replacement_member_id,
        start_date=successor_start,
        board_minute_ref=data.board_minute_ref,
        replaces_id=appointment.id,
        created_by=actor_id,
    )
    session.add(successor)
    await session.flush()
    return successor


async def remove_appointment(session: AsyncSession, appointment: LeaderAppointment) -> None:
    term = await require_term(session, appointment.term_id, lock=True)
    if term.status != TermStatus.DRAFT:
        raise conflict(
            "TERM_NOT_DRAFT", "Only appointments of a draft term are removed; others are ended"
        )
    await session.delete(appointment)
    await session.flush()


async def end_for_member(
    session: AsyncSession, member_id: int, last_day: date, status: MembershipStatus
) -> int:
    """A member who is no longer active leaves their posts in the current term (BRL-09).
    Returns how many appointments ended."""
    rows = await session.execute(
        select(LeaderAppointment)
        .join(LeadershipTerm, LeadershipTerm.id == LeaderAppointment.term_id)
        .where(
            LeaderAppointment.member_id == member_id,
            LeaderAppointment.status == AppointmentStatus.ACTIVE,
            LeadershipTerm.status == TermStatus.CURRENT,
        )
    )
    ended = 0
    for appointment in rows.scalars():
        appointment.status = AppointmentStatus.ENDED
        appointment.end_date = max(last_day, appointment.start_date)
        appointment.end_reason = f"Membership status: {status.value}"
        ended += 1
    return ended


# --- Output ----------------------------------------------------------------------------


def term_allowed(principal: Principal, term: LeadershipTerm, appointments: int) -> list[TermAction]:
    if not principal.has(MANAGE):
        return []
    out: list[TermAction] = []
    if term.status in OPEN:
        out += ["edit", "appoint"]
    if term.status == TermStatus.DRAFT:
        out.append("activate")
        if appointments == 0:
            out.append("copy")
    if term.status == TermStatus.CURRENT:
        out.append("close")
    return out


def appointment_allowed(
    principal: Principal, term_status: TermStatus, status: AppointmentStatus
) -> list[AppointmentAction]:
    if not principal.has(MANAGE):
        return []
    if term_status == TermStatus.DRAFT:
        return ["remove"]
    if term_status == TermStatus.CURRENT and status == AppointmentStatus.ACTIVE:
        return ["end"]
    return []


async def _counts(session: AsyncSession, term_ids: list[int]) -> Counter[int]:
    if not term_ids:
        return Counter()
    rows = await session.execute(
        select(LeaderAppointment.term_id, func.count())
        .where(
            LeaderAppointment.term_id.in_(term_ids),
            LeaderAppointment.status == AppointmentStatus.ACTIVE,
        )
        .group_by(LeaderAppointment.term_id)
    )
    return Counter({term_id: count for term_id, count in rows.all()})


def _term_out(principal: Principal, term: LeadershipTerm, active: int, total: int) -> TermOut:
    return TermOut(
        id=term.id,
        term_year=term.term_year,
        start_date=term.start_date,
        end_date=term.end_date,
        election_date=term.election_date,
        board_minute_ref=term.board_minute_ref,
        status=term.status,
        active_appointments=active,
        allowed=term_allowed(principal, term, total),
    )


async def term_outs(
    session: AsyncSession, principal: Principal, terms: list[LeadershipTerm]
) -> list[TermOut]:
    ids = [t.id for t in terms]
    active = await _counts(session, ids)
    totals: Counter[int] = Counter()
    if ids:
        rows = await session.execute(
            select(LeaderAppointment.term_id, func.count())
            .where(LeaderAppointment.term_id.in_(ids))
            .group_by(LeaderAppointment.term_id)
        )
        totals = Counter(dict(rows.all()))
    return [_term_out(principal, t, active[t.id], totals[t.id]) for t in terms]


@dataclass(frozen=True)
class HistoryFilter:
    appointment_id: int | None = None
    term_id: int | None = None
    member_id: int | None = None
    department_id: int | None = None
    church_offices: bool = False


async def appointment_outs(
    session: AsyncSession, principal: Principal, where: HistoryFilter
) -> list[AppointmentOut]:
    query = (
        select(LeaderAppointment, LeadershipTerm, Position, Department, Member)
        .join(LeadershipTerm, LeadershipTerm.id == LeaderAppointment.term_id)
        .join(Position, Position.id == LeaderAppointment.position_id)
        .outerjoin(Department, Department.id == Position.department_id)
        .join(Member, Member.id == LeaderAppointment.member_id)
        .order_by(
            LeadershipTerm.term_year.desc(),
            Position.department_id.is_not(None),
            Department.display_order,
            Position.display_order,
            LeaderAppointment.start_date,
            LeaderAppointment.id,
        )
    )
    if where.appointment_id is not None:
        query = query.where(LeaderAppointment.id == where.appointment_id)
    if where.term_id is not None:
        query = query.where(LeaderAppointment.term_id == where.term_id)
    if where.member_id is not None:
        query = query.where(LeaderAppointment.member_id == where.member_id)
    if where.church_offices:
        query = query.where(Position.department_id.is_(None))
    elif where.department_id is not None:
        query = query.where(Position.department_id == where.department_id)
    return [
        AppointmentOut(
            id=a.id,
            term_id=t.id,
            term_year=t.term_year,
            term_status=t.status,
            position_id=p.id,
            position_code=p.code,
            title_sw=p.title_sw,
            title_en=p.title_en,
            is_head=p.is_head,
            department_id=d.id if d else None,
            department_code=d.code if d else None,
            department_name_sw=d.name_sw if d else None,
            department_name_en=d.name_en if d else None,
            member_id=m.id,
            member_no=m.member_no,
            member_name=full_name(m),
            member_status=m.membership_status,
            start_date=a.start_date,
            end_date=a.end_date,
            status=a.status,
            end_reason=a.end_reason,
            board_minute_ref=a.board_minute_ref,
            replaces_id=a.replaces_id,
            allowed=appointment_allowed(principal, t.status, a.status),
        )
        for a, t, p, d, m in (await session.execute(query)).all()
    ]


async def term_detail(
    session: AsyncSession, principal: Principal, term: LeadershipTerm
) -> TermDetail:
    appointments = await appointment_outs(session, principal, HistoryFilter(term_id=term.id))
    active = sum(a.status == AppointmentStatus.ACTIVE for a in appointments)
    out = _term_out(principal, term, active, len(appointments))
    return TermDetail(**out.model_dump(), appointments=appointments)


_LEADERS = table(
    "v_current_department_leaders",
    column("department_id"),
    column("position_id"),
    column("title_sw"),
    column("title_en"),
    column("is_head"),
    column("display_order"),
    column("appointment_id"),
    column("start_date"),
    column("member_id"),
    column("member_no"),
    column("member_name"),
    column("phone"),
)


async def current_leaders(
    session: AsyncSession, principal: Principal, department_id: int
) -> list[CurrentLeader]:
    """BR-DEP-04, from v_current_department_leaders. Phone numbers only for member readers."""
    show_phone = principal.department_scope("members.read") is None and principal.has(
        "members.read"
    )
    v = _LEADERS.c
    rows = await session.execute(
        select(_LEADERS)
        .where(v.department_id == department_id)
        .order_by(v.display_order, v.start_date, v.appointment_id)
    )
    return [
        CurrentLeader(
            appointment_id=r.appointment_id,
            position_id=r.position_id,
            title_sw=r.title_sw,
            title_en=r.title_en,
            is_head=bool(r.is_head),
            member_id=r.member_id,
            member_no=r.member_no,
            member_name=r.member_name,
            phone=r.phone if show_phone else None,
            start_date=r.start_date,
        )
        for r in rows
    ]


async def current_office_holders(session: AsyncSession, code: str) -> list[str]:
    """Names of who holds a church office (no department) now, e.g. "CLERK": for the
    signature lines of letters and reports."""
    rows = await session.execute(
        select(Member)
        .join(LeaderAppointment, LeaderAppointment.member_id == Member.id)
        .join(LeadershipTerm, LeadershipTerm.id == LeaderAppointment.term_id)
        .join(Position, Position.id == LeaderAppointment.position_id)
        .where(
            LeadershipTerm.status == TermStatus.CURRENT,
            LeaderAppointment.status == AppointmentStatus.ACTIVE,
            Position.department_id.is_(None),
            Position.code == code,
        )
        .order_by(LeaderAppointment.start_date, LeaderAppointment.id)
    )
    return [full_name(m) for m in rows.scalars()]


PASTOR = "PASTOR"
"""Signer code for the pastor, whose name is in the church profile (no church office)."""


async def signer_name(session: AsyncSession, code: str) -> str | None:
    """Who signs a letter or report as `code`: a church office from the current term
    (several holders joined by commas), or PASTOR from the church profile. None when
    nobody is recorded, so the line is left for a name to be written in."""
    if code == PASTOR:
        profile = await session.get(ChurchProfile, 1)
        return profile.pastor_name if profile and profile.pastor_name else None
    names = await current_office_holders(session, code)
    return ", ".join(names) if names else None
