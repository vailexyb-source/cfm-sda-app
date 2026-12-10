"""Members and households: registration, edits, status changes (BR-MEM-01 to BR-MEM-10).

Every change is audited with before and after values, which is the member's history
(BR-MEM-03). Members are never deleted (BR-MEM-10): they change status instead.
"""

from datetime import date
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.audit import RequestContext
from app.core.errors import business_rule, not_found
from app.modules.church.models import Church
from app.modules.leadership import service as leadership
from app.modules.members import repository
from app.modules.members.models import (
    Household,
    Member,
    MembershipStatus,
    MemberStatusHistory,
)
from app.modules.members.schemas import (
    HouseholdCreate,
    HouseholdUpdate,
    MemberCreate,
    MemberUpdate,
    StatusChange,
)
from app.modules.users.repository import Principal

# Fields that may be cleared (set to null) with PATCH; the rest are required.
_REQUIRED = frozenset({"first_name", "last_name", "gender"})


def snapshot(m: Member) -> dict[str, Any]:
    """The audited view of a member: every stored field, as JSON values."""
    data: dict[str, Any] = {}
    for column in Member.__table__.columns:
        if column.key in {"id", "created_at", "updated_at", "created_by", "updated_by"}:
            continue
        value = getattr(m, column.key)
        if isinstance(value, date):
            value = value.isoformat()
        elif hasattr(value, "value"):
            value = value.value  # enums
        data[column.key] = value
    return data


async def require_member(session: AsyncSession, member_id: int) -> Member:
    member = await session.get(Member, member_id)
    if member is None or member.deleted_at is not None:
        raise not_found("MEMBER_NOT_FOUND", "Member not found")
    return member


async def _check(session: AsyncSession, m: Member, today: date) -> None:
    """Rules on the whole record, after the change is applied."""
    for label, value in (
        ("DATE_OF_BIRTH", m.date_of_birth),
        ("JOIN_DATE", m.join_date),
        ("BAPTISM_DATE", m.baptism_date),
    ):
        if value is not None and value > today:
            raise business_rule(f"{label}_IN_FUTURE", f"{label.lower()} is in the future")
    if m.date_of_birth and m.date_of_birth.year < 1900:
        raise business_rule("DATE_OF_BIRTH_TOO_EARLY", "date of birth before 1900")
    for label, value in (("BAPTISM_DATE", m.baptism_date), ("JOIN_DATE", m.join_date)):
        if value is not None and m.date_of_birth is not None and value < m.date_of_birth:
            raise business_rule(f"{label}_BEFORE_BIRTH", f"{label.lower()} is before birth")
    if m.household_role is not None and m.household_id is None:
        raise business_rule("HOUSEHOLD_ROLE_WITHOUT_HOUSEHOLD", "Choose the household first")
    if m.household_id is not None:
        household = await session.get(Household, m.household_id)
        if household is None:
            raise business_rule("HOUSEHOLD_NOT_FOUND", "Household does not exist")
    if m.previous_church_id is not None and await session.get(Church, m.previous_church_id) is None:
        raise business_rule("CHURCH_NOT_FOUND", "Previous church does not exist")


def _values(data: MemberCreate | MemberUpdate, *, exclude_unset: bool) -> dict[str, Any]:
    values = data.model_dump(exclude_unset=exclude_unset)
    if values.get("email") is not None:
        values["email"] = str(values["email"]).lower()
    return values


async def create_member(
    session: AsyncSession, ctx: RequestContext, actor: Principal, data: MemberCreate, today: date
) -> Member:
    member = await register(session, ctx, actor, data, today)
    await session.commit()
    await session.refresh(member)
    return member


async def register(
    session: AsyncSession, ctx: RequestContext, actor: Principal, data: MemberCreate, today: date
) -> Member:
    """A new member record with its first status row and audit entry; not committed."""
    member = Member(**_values(data, exclude_unset=False), created_by=actor.user_id)
    await _check(session, member, today)
    # Last, so the number sequence is locked only for the rest of this transaction.
    member.member_no = await repository.next_member_no(session)
    session.add(member)
    await session.flush()
    session.add(
        MemberStatusHistory(
            member_id=member.id,
            from_status=None,
            to_status=member.membership_status.value,
            effective_date=member.join_date or today,
            reason="Registered",
            changed_by=actor.user_id,
        )
    )
    audit.record(
        session,
        ctx,
        action="CREATE",
        entity_type="member",
        entity_id=member.id,
        user_id=actor.user_id,
        after=snapshot(member),
    )
    return member


async def update_member(
    session: AsyncSession,
    ctx: RequestContext,
    actor: Principal,
    member_id: int,
    data: MemberUpdate,
    today: date,
) -> Member:
    member = await require_member(session, member_id)
    before = snapshot(member)
    for field, value in _values(data, exclude_unset=True).items():
        if value is None and field in _REQUIRED:
            continue  # required fields cannot be cleared
        setattr(member, field, value)
    member.updated_by = actor.user_id
    await _check(session, member, today)
    after = snapshot(member)
    if after != before:
        audit.record(
            session,
            ctx,
            action="UPDATE",
            entity_type="member",
            entity_id=member.id,
            user_id=actor.user_id,
            before={k: v for k, v in before.items() if after[k] != v},
            after={k: v for k, v in after.items() if before[k] != v},
        )
    await session.commit()
    await session.refresh(member)
    return member


async def apply_status(
    session: AsyncSession,
    member: Member,
    status: MembershipStatus,
    effective_date: date,
    reason: str,
    board_minute_ref: str | None,
    actor_id: int,
) -> int:
    """Changes the status and records it in the status history (BR-MEM-05); someone no
    longer active stops leading in the current term (BRL-09). Does not commit or audit.
    Returns how many leadership posts ended."""
    old = member.membership_status
    member.membership_status = status
    member.updated_by = actor_id
    ended_posts = 0
    if old == MembershipStatus.ACTIVE and status != MembershipStatus.ACTIVE:
        ended_posts = await leadership.end_for_member(session, member.id, effective_date, status)
    session.add(
        MemberStatusHistory(
            member_id=member.id,
            from_status=old.value,
            to_status=status.value,
            effective_date=effective_date,
            reason=reason,
            board_minute_ref=board_minute_ref,
            changed_by=actor_id,
        )
    )
    return ended_posts


async def change_status(
    session: AsyncSession,
    ctx: RequestContext,
    actor: Principal,
    member_id: int,
    data: StatusChange,
    today: date,
) -> Member:
    """BR-MEM-05: every status change keeps its reason, effective date and board minute."""
    member = await require_member(session, member_id)
    if data.status == member.membership_status:
        raise business_rule("STATUS_UNCHANGED", "The member already has this status")
    if data.effective_date > today:
        raise business_rule("EFFECTIVE_DATE_IN_FUTURE", "The effective date is in the future")
    old = member.membership_status
    ended_posts = await apply_status(
        session,
        member,
        data.status,
        data.effective_date,
        data.reason,
        data.board_minute_ref,
        actor.user_id,
    )
    audit.record(
        session,
        ctx,
        action="STATUS_CHANGE",
        entity_type="member",
        entity_id=member.id,
        user_id=actor.user_id,
        before={"membership_status": old.value},
        after={
            "membership_status": data.status.value,
            "effective_date": data.effective_date.isoformat(),
            "reason": data.reason,
            "board_minute_ref": data.board_minute_ref,
            "leadership_posts_ended": ended_posts,
        },
    )
    await session.commit()
    await session.refresh(member)
    return member


# --- Households ------------------------------------------------------------------------


def _household_snapshot(h: Household) -> dict[str, Any]:
    return {"name": h.name, "address": h.address, "phone": h.phone, "is_active": h.is_active}


async def create_household(
    session: AsyncSession, ctx: RequestContext, actor: Principal, data: HouseholdCreate
) -> Household:
    household = Household(**data.model_dump(), created_by=actor.user_id)
    session.add(household)
    await session.flush()
    audit.record(
        session,
        ctx,
        action="CREATE",
        entity_type="household",
        entity_id=household.id,
        user_id=actor.user_id,
        after=_household_snapshot(household),
    )
    await session.commit()
    await session.refresh(household)
    return household


async def update_household(
    session: AsyncSession,
    ctx: RequestContext,
    actor: Principal,
    household_id: int,
    data: HouseholdUpdate,
) -> Household:
    household = await session.get(Household, household_id)
    if household is None:
        raise not_found("HOUSEHOLD_NOT_FOUND", "Household not found")
    before = _household_snapshot(household)
    for field, value in data.model_dump(exclude_unset=True).items():
        if value is None and field in {"name", "is_active"}:
            continue
        setattr(household, field, value)
    household.updated_by = actor.user_id
    audit.record(
        session,
        ctx,
        action="UPDATE",
        entity_type="household",
        entity_id=household.id,
        user_id=actor.user_id,
        before=before,
        after=_household_snapshot(household),
    )
    await session.commit()
    await session.refresh(household)
    return household
