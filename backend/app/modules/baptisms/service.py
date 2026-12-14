"""Baptisms (BR-BAP-01..05).

A baptism event is recorded after it took place. Each person baptized becomes an active
member who joined by baptism, with the event's date, place and pastor on their record
(BR-BAP-02). Someone already on record (a child, an adherent, a former member) is linked
instead of being entered twice (BR-BAP-03). Each gets a certificate number,
UB-<year>-NNNN, from the event's year (BR-BAP-04).
"""

from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.audit import RequestContext
from app.core.errors import business_rule, conflict, not_found
from app.core.numbers import next_number
from app.modules.baptisms.models import BaptismEvent, BaptismRecord
from app.modules.baptisms.schemas import (
    BaptismRecordOut,
    CandidateAdd,
    EventAction,
    EventCreate,
    EventOut,
    EventSummary,
    EventUpdate,
)
from app.modules.members import service as members
from app.modules.members.models import JoinMethod, Member, MembershipStatus
from app.modules.members.repository import full_name
from app.modules.users.models import User
from app.modules.users.repository import Principal

MANAGE = "baptisms.manage"
# Who may be linked to a baptism: someone on record who is not (or no longer) a member.
MAY_BE_BAPTIZED = (
    MembershipStatus.NON_MEMBER,
    MembershipStatus.INACTIVE,
    MembershipStatus.REMOVED,
)


def _not_future(day: date, today: date) -> None:
    if day > today:
        raise business_rule("BAPTISM_DATE_IN_FUTURE", "Record a baptism once it took place")


async def require_event(
    session: AsyncSession, event_id: int, *, lock: bool = False
) -> BaptismEvent:
    query = select(BaptismEvent).where(BaptismEvent.id == event_id)
    if lock:
        query = query.with_for_update()
    event = (await session.execute(query)).scalar_one_or_none()
    if event is None:
        raise not_found("BAPTISM_EVENT_NOT_FOUND", "Baptism not found")
    return event


async def require_record(session: AsyncSession, record_id: int) -> BaptismRecord:
    record = await session.get(BaptismRecord, record_id)
    if record is None:
        raise not_found("BAPTISM_RECORD_NOT_FOUND", "Baptism record not found")
    return record


async def _count(session: AsyncSession, event_id: int) -> int:
    return (
        await session.scalar(
            select(func.count())
            .select_from(BaptismRecord)
            .where(BaptismRecord.baptism_event_id == event_id)
        )
        or 0
    )


def event_snapshot(e: BaptismEvent) -> dict[str, Any]:
    return {
        "event_date": e.event_date.isoformat(),
        "location": e.location,
        "officiating_pastor": e.officiating_pastor,
        "notes": e.notes,
    }


async def create_event(
    session: AsyncSession, data: EventCreate, actor_id: int, today: date
) -> BaptismEvent:
    _not_future(data.event_date, today)
    event = BaptismEvent(**data.model_dump(), created_by=actor_id, updated_by=actor_id)
    session.add(event)
    await session.flush()
    await session.refresh(event)
    return event


async def update_event(
    session: AsyncSession, event: BaptismEvent, data: EventUpdate, actor_id: int, today: date
) -> None:
    changes = data.model_dump(exclude_unset=True)
    details = {k: v for k, v in changes.items() if k != "notes" and v is not None}
    if any(getattr(event, k) != v for k, v in details.items()) and await _count(session, event.id):
        raise conflict(
            "BAPTISM_EVENT_HAS_CANDIDATES",
            "People are recorded at this baptism: only the notes can change",
        )
    if "event_date" in details:
        _not_future(details["event_date"], today)
    for key, value in details.items():
        setattr(event, key, value)
    if "notes" in changes:
        event.notes = changes["notes"]
    event.updated_by = actor_id


def _baptism_fields(member: Member) -> dict[str, Any]:
    return {
        "membership_status": member.membership_status.value,
        "join_method": member.join_method.value if member.join_method else None,
        "join_date": member.join_date.isoformat() if member.join_date else None,
        "baptism_date": member.baptism_date.isoformat() if member.baptism_date else None,
        "baptism_place": member.baptism_place,
        "baptized_by": member.baptized_by,
    }


async def _link_existing(
    session: AsyncSession,
    ctx: RequestContext,
    event: BaptismEvent,
    member_id: int,
    actor_id: int,
) -> Member:
    member = await members.require_member(session, member_id)
    if await session.scalar(select(BaptismRecord.id).where(BaptismRecord.member_id == member.id)):
        raise conflict("BAPTISM_ALREADY_RECORDED", "This person's baptism is already recorded")
    if member.membership_status == MembershipStatus.ACTIVE:
        raise business_rule("MEMBER_ALREADY_ACTIVE", "The person is already a member here")
    if member.membership_status not in MAY_BE_BAPTIZED:
        raise business_rule(
            "MEMBER_CANNOT_BE_BAPTIZED", "This record cannot be linked to a baptism"
        )
    if member.date_of_birth is not None and member.date_of_birth > event.event_date:
        raise business_rule("BAPTISM_DATE_BEFORE_BIRTH", "The baptism is before their birth")
    before = _baptism_fields(member)
    member.join_method = JoinMethod.BAPTISM
    member.join_date = event.event_date
    member.baptism_date = event.event_date
    member.baptism_place = event.location
    member.baptized_by = event.officiating_pastor
    reason = "Baptized"
    await members.apply_status(
        session, member, MembershipStatus.ACTIVE, event.event_date, reason, None, actor_id
    )
    audit.record(
        session,
        ctx,
        action="STATUS_CHANGE",
        entity_type="member",
        entity_id=member.id,
        user_id=actor_id,
        before=before,
        after={
            **_baptism_fields(member),
            "effective_date": event.event_date.isoformat(),
            "reason": reason,
            "baptism_event_id": event.id,
        },
    )
    return member


async def add_candidate(
    session: AsyncSession,
    ctx: RequestContext,
    actor: Principal,
    event: BaptismEvent,
    data: CandidateAdd,
    today: date,
) -> BaptismRecord:
    """BR-BAP-02/03: the person becomes an active member joined by baptism."""
    if data.new_member is not None:
        person = data.new_member.model_copy(
            update={
                "membership_status": MembershipStatus.ACTIVE,
                "join_method": JoinMethod.BAPTISM,
                "join_date": event.event_date,
                "baptism_date": event.event_date,
                "baptism_place": event.location,
                "baptized_by": event.officiating_pastor,
            }
        )
        member = await members.register(session, ctx, actor, person, today)
    else:
        member = await _link_existing(session, ctx, event, data.member_id or 0, actor.user_id)
    year = event.event_date.year
    record = BaptismRecord(
        baptism_event_id=event.id,
        member_id=member.id,
        certificate_no=await next_number(session, "BAPTISM_CERT", year, f"UB-{year}-"),
        created_by=actor.user_id,
        updated_by=actor.user_id,
    )
    session.add(record)
    try:
        await session.flush()
    except IntegrityError as exc:  # recorded by a parallel request
        await session.rollback()
        raise conflict(
            "BAPTISM_ALREADY_RECORDED", "This person's baptism is already recorded"
        ) from exc
    await session.refresh(record)
    return record


# --- Output ----------------------------------------------------------------------------


def allowed(principal: Principal) -> list[EventAction]:
    if not principal.has(MANAGE):
        return []
    return ["edit", "add_candidate"]


@dataclass(frozen=True)
class RecordFilter:
    event_id: int | None = None
    member_id: int | None = None
    record_id: int | None = None


async def records(session: AsyncSession, where: RecordFilter) -> list[BaptismRecordOut]:
    query = (
        select(BaptismRecord, BaptismEvent, Member)
        .join(BaptismEvent, BaptismEvent.id == BaptismRecord.baptism_event_id)
        .join(Member, Member.id == BaptismRecord.member_id)
        .order_by(BaptismRecord.certificate_no)
    )
    if where.event_id is not None:
        query = query.where(BaptismRecord.baptism_event_id == where.event_id)
    if where.member_id is not None:
        query = query.where(BaptismRecord.member_id == where.member_id)
    if where.record_id is not None:
        query = query.where(BaptismRecord.id == where.record_id)
    return [
        BaptismRecordOut(
            id=r.id,
            baptism_event_id=e.id,
            event_date=e.event_date,
            location=e.location,
            officiating_pastor=e.officiating_pastor,
            member_id=m.id,
            member_no=m.member_no,
            member_name=full_name(m),
            gender=m.gender,
            date_of_birth=m.date_of_birth,
            member_status=m.membership_status,
            certificate_no=r.certificate_no,
            created_at=r.created_at,
        )
        for r, e, m in (await session.execute(query)).all()
    ]


async def summaries(
    session: AsyncSession,
    date_from: date | None = None,
    date_to: date | None = None,
    event_id: int | None = None,
) -> list[EventSummary]:
    """Newest first, at most 500, with how many were baptized at each (BR-BAP-05)."""
    baptized = (
        select(func.count())
        .select_from(BaptismRecord)
        .where(BaptismRecord.baptism_event_id == BaptismEvent.id)
        .scalar_subquery()
    )
    query = (
        select(BaptismEvent, baptized, User.full_name)
        .outerjoin(User, User.id == BaptismEvent.created_by)
        .order_by(BaptismEvent.event_date.desc(), BaptismEvent.id.desc())
        .limit(500)
    )
    if date_from is not None:
        query = query.where(BaptismEvent.event_date >= date_from)
    if date_to is not None:
        query = query.where(BaptismEvent.event_date <= date_to)
    if event_id is not None:
        query = query.where(BaptismEvent.id == event_id)
    return [
        EventSummary(
            id=e.id,
            event_date=e.event_date,
            location=e.location,
            officiating_pastor=e.officiating_pastor,
            notes=e.notes,
            baptized=count,
            created_by_name=creator,
        )
        for e, count, creator in (await session.execute(query)).all()
    ]


async def one(session: AsyncSession, principal: Principal, event_id: int) -> EventOut:
    found = await summaries(session, event_id=event_id)
    if not found:
        raise not_found("BAPTISM_EVENT_NOT_FOUND", "Baptism not found")
    summary = found[0]
    return EventOut(
        **summary.model_dump(),
        records=await records(session, RecordFilter(event_id=event_id)),
        allowed=allowed(principal),
    )
