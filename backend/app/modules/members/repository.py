"""Database access for members and households."""

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlalchemy import ColumnElement, Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import AuditLog, NumberSequence
from app.core.text import like_escape, normalize_phone
from app.modules.church.models import Church
from app.modules.members.models import (
    Gender,
    Household,
    Member,
    MembershipStatus,
    MemberStatusHistory,
)
from app.modules.members.schemas import (
    AGE_BANDS,
    AgeBand,
    DuplicateOut,
    FieldChange,
    HistoryEntry,
    MemberListItem,
    MemberOut,
    MemberStats,
    Ref,
    StatusHistoryOut,
)
from app.modules.users.models import User

# Upper and lower age of each band, inclusive (None = open).
_BAND_LIMITS: dict[AgeBand, tuple[int, int | None]] = {
    "0-12": (0, 12),
    "13-18": (13, 18),
    "19-35": (19, 35),
    "36-59": (36, 59),
    "60+": (60, None),
}


def age_on(birth: date | None, today: date) -> int | None:
    if birth is None:
        return None
    return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))


def age_band(birth: date | None, today: date) -> AgeBand:
    age = age_on(birth, today)
    if age is None:
        return "UNKNOWN"
    for band, (low, high) in _BAND_LIMITS.items():
        if age >= low and (high is None or age <= high):
            return band
    return "UNKNOWN"  # a birth date in the future; the API refuses those


def _years_before(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:  # 29 February
        return day.replace(year=day.year - years, day=28)


def birth_dates_for(band: AgeBand, today: date) -> tuple[date | None, date | None]:
    """Earliest and latest birth date of people in the band today."""
    low, high = _BAND_LIMITS[band]
    latest = _years_before(today, low)
    earliest = None if high is None else _years_before(today, high + 1) + timedelta(days=1)
    return earliest, latest


def full_name(m: Member) -> str:
    return " ".join(p for p in (m.first_name, m.middle_name, m.last_name) if p)


@dataclass(frozen=True)
class MemberFilters:
    q: str | None = None
    statuses: Sequence[MembershipStatus] = ()
    gender: Gender | None = None
    household_id: int | None = None
    age_band: AgeBand | None = None


_PHONE_QUERY = re.compile(r"\+?[\d\s()-]+")
_PHONE_SPACING = re.compile(r"[\s()-]")


def search_conditions(q: str) -> list[Any]:
    """Each word must match the start of a name, the member number or the phone. A query
    of only digits and phone punctuation is one phone number, however it is spaced."""
    conditions: list[Any] = []
    words = [_PHONE_SPACING.sub("", q)] if _PHONE_QUERY.fullmatch(q.strip()) else q.split()
    for word in words[:5]:
        prefix = f"{like_escape(word)}%"
        options: list[ColumnElement[bool]] = [
            Member.first_name.like(prefix),
            Member.middle_name.like(prefix),
            Member.last_name.like(prefix),
            Member.member_no.like(f"%{like_escape(word)}%"),
        ]
        try:
            phone = normalize_phone(word)
        except ValueError:
            phone = None
        if phone:
            options.append(Member.phone == phone)
            options.append(Member.alt_phone == phone)
        # Part of a phone number ("0712 34"): match the digits anywhere, without the
        # leading 0 that the stored "+255..." form drops.
        digits = word.lstrip("+").lstrip("0")
        if digits.isdigit() and len(digits) >= 4:
            options.append(Member.phone.like(f"%{digits}%"))
            options.append(Member.alt_phone.like(f"%{digits}%"))
        conditions.append(or_(*options))
    return conditions


def filtered[Q: Select](query: Q, filters: MemberFilters, today: date) -> Q:  # type: ignore[type-arg]
    query = query.where(Member.deleted_at.is_(None))
    if filters.q and filters.q.strip():
        query = query.where(and_(*search_conditions(filters.q.strip())))
    if filters.statuses:
        query = query.where(Member.membership_status.in_(filters.statuses))
    if filters.gender:
        query = query.where(Member.gender == filters.gender)
    if filters.household_id is not None:
        query = query.where(Member.household_id == filters.household_id)
    if filters.age_band == "UNKNOWN":
        query = query.where(Member.date_of_birth.is_(None))
    elif filters.age_band:
        earliest, latest = birth_dates_for(filters.age_band, today)
        query = query.where(Member.date_of_birth <= latest)
        if earliest is not None:
            query = query.where(Member.date_of_birth >= earliest)
    return query


def list_item(m: Member, household: Household | None, today: date) -> MemberListItem:
    return MemberListItem(
        id=m.id,
        member_no=m.member_no,
        first_name=m.first_name,
        middle_name=m.middle_name,
        last_name=m.last_name,
        full_name=full_name(m),
        gender=m.gender,
        age=age_on(m.date_of_birth, today),
        phone=m.phone,
        membership_status=m.membership_status,
        household=Ref(id=household.id, name=household.name) if household else None,
    )


ORDERINGS = {
    "name": (Member.last_name, Member.first_name, Member.id),
    "member_no": (Member.member_no,),
    "newest": (Member.id.desc(),),
}


async def search_members(
    session: AsyncSession,
    filters: MemberFilters,
    today: date,
    *,
    order: str = "name",
    page: int = 1,
    page_size: int | None = 50,
) -> tuple[list[MemberListItem], int]:
    base = filtered(select(Member, Household).outerjoin(Household), filters, today)
    total = await session.scalar(filtered(select(func.count(Member.id)), filters, today)) or 0
    query = base.order_by(*ORDERINGS.get(order, ORDERINGS["name"]))
    if page_size is not None:
        query = query.limit(page_size).offset((page - 1) * page_size)
    rows = (await session.execute(query)).all()
    return [list_item(m, h, today) for m, h in rows], total


async def member_detail(session: AsyncSession, member: Member, today: date) -> MemberOut:
    household = await session.get(Household, member.household_id) if member.household_id else None
    church = (
        await session.get(Church, member.previous_church_id) if member.previous_church_id else None
    )
    history_rows = await session.execute(
        select(MemberStatusHistory, User.full_name)
        .outerjoin(User, User.id == MemberStatusHistory.changed_by)
        .where(MemberStatusHistory.member_id == member.id)
        .order_by(MemberStatusHistory.effective_date.desc(), MemberStatusHistory.id.desc())
    )
    status_history = [
        StatusHistoryOut(
            from_status=h.from_status,
            to_status=h.to_status,
            effective_date=h.effective_date,
            reason=h.reason,
            board_minute_ref=h.board_minute_ref,
            changed_by_name=name,
            changed_at=h.changed_at,
        )
        for h, name in history_rows
    ]
    item = list_item(member, household, today)
    return MemberOut(
        **item.model_dump(),
        date_of_birth=member.date_of_birth,
        marital_status=member.marital_status,
        alt_phone=member.alt_phone,
        email=member.email,
        residence=member.residence,
        occupation=member.occupation,
        household_role=member.household_role,
        join_method=member.join_method,
        join_date=member.join_date,
        baptism_date=member.baptism_date,
        baptism_place=member.baptism_place,
        baptized_by=member.baptized_by,
        previous_church=Ref(id=church.id, name=church.name) if church else None,
        notes=member.notes,
        created_at=member.created_at,
        updated_at=member.updated_at,
        status_history=status_history,
    )


async def find_duplicates(
    session: AsyncSession,
    *,
    first_name: str | None,
    last_name: str | None,
    date_of_birth: date | None,
    phone: str | None,
    exclude_id: int | None,
    today: date,
) -> list[DuplicateOut]:
    """BR-MEM-07: same first and last name (stronger with the same birth date), or the same
    phone number. Names compare without case (the table's collation)."""
    conditions = []
    if first_name and last_name:
        conditions.append(and_(Member.first_name == first_name, Member.last_name == last_name))
    if phone:
        conditions.append(or_(Member.phone == phone, Member.alt_phone == phone))
    if not conditions:
        return []
    query = (
        select(Member, Household)
        .outerjoin(Household)
        .where(or_(*conditions), Member.deleted_at.is_(None))
        .order_by(Member.id)
        .limit(20)
    )
    if exclude_id is not None:
        query = query.where(Member.id != exclude_id)
    found: list[DuplicateOut] = []
    for m, h in (await session.execute(query)).all():
        same_name = (
            first_name is not None
            and last_name is not None
            and m.first_name.casefold() == first_name.casefold()
            and m.last_name.casefold() == last_name.casefold()
        )
        if same_name and date_of_birth is not None and m.date_of_birth == date_of_birth:
            reason = "NAME_AND_BIRTH_DATE"
        elif phone and phone in (m.phone, m.alt_phone):
            reason = "PHONE"
        else:
            reason = "NAME"
        found.append(DuplicateOut(reason=reason, member=list_item(m, h, today)))
    strength = {"NAME_AND_BIRTH_DATE": 0, "PHONE": 1, "NAME": 2}
    return sorted(found, key=lambda d: strength[d.reason])


async def next_member_no(session: AsyncSession) -> str:
    """Takes the next number under a row lock, inside the caller's transaction, so two
    clerks saving at once never get the same number (BR-MEM-02)."""
    sequence = (
        await session.execute(
            select(NumberSequence)
            .where(NumberSequence.code == "MEMBER", NumberSequence.year == 0)
            .with_for_update()
        )
    ).scalar_one()
    value = sequence.next_value
    sequence.next_value = value + 1
    return f"{sequence.prefix}{str(value).zfill(sequence.pad_length)}"


async def stats(session: AsyncSession, today: date) -> MemberStats:
    rows = (
        await session.execute(
            select(
                Member.membership_status, Member.gender, Member.date_of_birth, Member.join_date
            ).where(Member.deleted_at.is_(None))
        )
    ).all()
    by_status: Counter[str] = Counter({s.value: 0 for s in MembershipStatus})
    gender: Counter[str] = Counter({g.value: 0 for g in Gender})
    bands: Counter[str] = Counter(dict.fromkeys(AGE_BANDS, 0))
    years: Counter[str] = Counter()
    for status, sex, birth, joined in rows:
        by_status[status.value] += 1
        if status is MembershipStatus.ACTIVE:
            gender[sex.value] += 1
            bands[age_band(birth, today)] += 1
            years[str(joined.year) if joined else "UNKNOWN"] += 1
    return MemberStats(
        total=len(rows),
        by_status=dict(by_status),
        active_by_gender=dict(gender),
        active_by_age_band=dict(bands),
        active_by_join_year=dict(sorted(years.items())),
    )


def _changes(before: dict[str, Any] | None, after: dict[str, Any] | None) -> list[FieldChange]:
    before, after = before or {}, after or {}
    return [
        FieldChange(field=key, before=before.get(key), after=after.get(key))
        for key in sorted(set(before) | set(after))
        if before.get(key) != after.get(key)
    ]


async def history(session: AsyncSession, member_id: int) -> list[HistoryEntry]:
    """BR-MEM-03: every change to the record, from the audit log, newest first."""
    rows = await session.execute(
        select(AuditLog, User.full_name)
        .outerjoin(User, User.id == AuditLog.user_id)
        .where(AuditLog.entity_type == "member", AuditLog.entity_id == str(member_id))
        .order_by(AuditLog.id.desc())
        .limit(500)
    )
    entries = [
        HistoryEntry(
            occurred_at=log.occurred_at,
            action=log.action,
            user_name=name,
            changes=_changes(log.before_data, log.after_data),
        )
        for log, name in rows
    ]
    await _label_references(session, [c for e in entries for c in e.changes])
    return entries


# Audited fields that hold an id, and the table whose name to show for it.
_REFERENCES: dict[str, type[Household] | type[Church]] = {
    "household_id": Household,
    "previous_church_id": Church,
}


async def _label_references(session: AsyncSession, changes: Sequence[FieldChange]) -> None:
    """Fills before_label / after_label with the household or church name (G23)."""
    for field, model in _REFERENCES.items():
        ids = {
            value
            for c in changes
            if c.field == field
            for value in (c.before, c.after)
            if isinstance(value, int)
        }
        if not ids:
            continue
        names: dict[int, str] = {
            row_id: name
            for row_id, name in await session.execute(
                select(model.id, model.name).where(model.id.in_(ids))
            )
        }
        for c in changes:
            if c.field == field:
                c.before_label = names.get(c.before) if isinstance(c.before, int) else None
                c.after_label = names.get(c.after) if isinstance(c.after, int) else None


async def household_member_counts(
    session: AsyncSession, household_ids: Sequence[int]
) -> dict[int, int]:
    if not household_ids:
        return {}
    rows = await session.execute(
        select(Member.household_id, func.count(Member.id))
        .where(Member.household_id.in_(household_ids), Member.deleted_at.is_(None))
        .group_by(Member.household_id)
    )
    return {hid: count for hid, count in rows if hid is not None}
