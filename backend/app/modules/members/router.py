"""/members and /households (System Design §2.4, Church & Membership).

Reading needs members.read held for the whole church: a department-limited grant
(DEPT_LEADER) is refused until members can be linked to departments (Phase 3), so a
department leader never sees the whole register (Security §4.2, §5).
"""

import io
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from openpyxl import Workbook
from openpyxl.styles import Font
from sqlalchemy import func, select

from app.core import audit
from app.core.clock import church_today
from app.core.errors import not_found
from app.core.text import clean, like_escape, normalize_phone
from app.modules.auth.dependencies import ContextDep, SessionDep, require, require_unscoped
from app.modules.members import repository, service
from app.modules.members.models import Gender, Household, Member, MembershipStatus
from app.modules.members.repository import MemberFilters
from app.modules.members.schemas import (
    AgeBand,
    DuplicateOut,
    HistoryEntry,
    HouseholdCreate,
    HouseholdDetail,
    HouseholdOut,
    HouseholdPage,
    HouseholdUpdate,
    MemberCreate,
    MemberListItem,
    MemberOut,
    MemberPage,
    MemberStats,
    MemberUpdate,
    StatusChange,
)
from app.modules.users.repository import Principal

router = APIRouter(tags=["members"])

ReadMembers = Annotated[Principal, Depends(require_unscoped("members.read"))]
WriteMembers = Annotated[Principal, Depends(require("members.write"))]
ChangeStatus = Annotated[Principal, Depends(require("members.status"))]

Order = Literal["name", "member_no", "newest"]


def _filters(
    q: Annotated[str | None, Query(max_length=100)] = None,
    status: Annotated[list[MembershipStatus] | None, Query()] = None,
    gender: Gender | None = None,
    household_id: int | None = None,
    age_band: AgeBand | None = None,
) -> MemberFilters:
    return MemberFilters(
        q=q, statuses=status or (), gender=gender, household_id=household_id, age_band=age_band
    )


FiltersDep = Annotated[MemberFilters, Depends(_filters)]


@router.get("/members")
async def list_members(
    session: SessionDep,
    _: ReadMembers,
    filters: FiltersDep,
    order: Order = "name",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> MemberPage:
    items, total = await repository.search_members(
        session, filters, church_today(), order=order, page=page, page_size=page_size
    )
    return MemberPage(items=items, total=total, page=page, page_size=page_size)


EXPORT_HEADERS = {
    "sw": [
        "Namba",
        "Jina la kwanza",
        "Jina la kati",
        "Jina la ukoo",
        "Jinsia",
        "Umri",
        "Simu",
        "Hali",
        "Kaya",
    ],
    "en": [
        "Number",
        "First name",
        "Middle name",
        "Last name",
        "Gender",
        "Age",
        "Phone",
        "Status",
        "Household",
    ],
}
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get(
    "/members/export",
    response_class=Response,
    responses={200: {"content": {XLSX: {}}, "description": "Excel workbook"}},
)
async def export_members(
    session: SessionDep,
    ctx: ContextDep,
    actor: ReadMembers,
    filters: FiltersDep,
    lang: Literal["sw", "en"] = "sw",
) -> Response:
    """BR-MEM-09: the filtered list as Excel. Contact columns only; exports are audited."""
    today = church_today()
    items, total = await repository.search_members(session, filters, today, page_size=None)
    workbook = Workbook()
    sheet = workbook.active
    if sheet is None:  # a new workbook always has one sheet
        raise RuntimeError("openpyxl created a workbook without a sheet")
    sheet.title = "Waumini" if lang == "sw" else "Members"
    sheet.append(EXPORT_HEADERS[lang])
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for m in items:
        sheet.append(
            [
                m.member_no,
                m.first_name,
                m.middle_name,
                m.last_name,
                m.gender.value,
                m.age,
                m.phone,
                m.membership_status.value,
                m.household.name if m.household else None,
            ]
        )
    sheet.freeze_panes = "A2"
    buffer = io.BytesIO()
    workbook.save(buffer)
    audit.record(
        session,
        ctx,
        action="EXPORT",
        entity_type="member",
        user_id=actor.user_id,
        after={
            "rows": total,
            "filters": {
                "q": filters.q,
                "status": [s.value for s in filters.statuses],
                "gender": filters.gender.value if filters.gender else None,
                "household_id": filters.household_id,
                "age_band": filters.age_band,
            },
        },
    )
    await session.commit()
    return Response(
        buffer.getvalue(),
        media_type=XLSX,
        headers={
            "Content-Disposition": f'attachment; filename="members-{today.isoformat()}.xlsx"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/members/stats")
async def member_stats(session: SessionDep, _: ReadMembers) -> MemberStats:
    return await repository.stats(session, church_today())


@router.get("/members/duplicates")
async def find_duplicates(
    session: SessionDep,
    _: WriteMembers,
    first_name: Annotated[str | None, Query(max_length=60)] = None,
    last_name: Annotated[str | None, Query(max_length=60)] = None,
    date_of_birth: date | None = None,
    phone: Annotated[str | None, Query(max_length=30)] = None,
    exclude_id: int | None = None,
) -> list[DuplicateOut]:
    """BR-MEM-07: possible duplicates to warn about before saving."""
    try:
        normalized_phone = normalize_phone(phone)
    except ValueError:
        normalized_phone = None
    return await repository.find_duplicates(
        session,
        first_name=clean(first_name),
        last_name=clean(last_name),
        date_of_birth=date_of_birth,
        phone=normalized_phone,
        exclude_id=exclude_id,
        today=church_today(),
    )


@router.post("/members", status_code=201)
async def create_member(
    body: MemberCreate, session: SessionDep, ctx: ContextDep, actor: WriteMembers
) -> MemberOut:
    today = church_today()
    member = await service.create_member(session, ctx, actor, body, today)
    return await repository.member_detail(session, member, today)


@router.get("/members/{member_id}")
async def get_member(member_id: int, session: SessionDep, _: ReadMembers) -> MemberOut:
    member = await service.require_member(session, member_id)
    return await repository.member_detail(session, member, church_today())


@router.patch("/members/{member_id}")
async def update_member(
    member_id: int, body: MemberUpdate, session: SessionDep, ctx: ContextDep, actor: WriteMembers
) -> MemberOut:
    today = church_today()
    member = await service.update_member(session, ctx, actor, member_id, body, today)
    return await repository.member_detail(session, member, today)


@router.post("/members/{member_id}/status")
async def change_member_status(
    member_id: int, body: StatusChange, session: SessionDep, ctx: ContextDep, actor: ChangeStatus
) -> MemberOut:
    today = church_today()
    member = await service.change_status(session, ctx, actor, member_id, body, today)
    return await repository.member_detail(session, member, today)


@router.get("/members/{member_id}/history")
async def member_history(member_id: int, session: SessionDep, _: ReadMembers) -> list[HistoryEntry]:
    await service.require_member(session, member_id)
    return await repository.history(session, member_id)


# --- Households ------------------------------------------------------------------------


@router.get("/households")
async def list_households(
    session: SessionDep,
    _: ReadMembers,
    q: Annotated[str | None, Query(max_length=100)] = None,
    include_inactive: bool = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> HouseholdPage:
    query = select(Household)
    if not include_inactive:
        query = query.where(Household.is_active.is_(True))
    if q and q.strip():
        query = query.where(Household.name.like(f"%{like_escape(q.strip())}%"))
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    households = (
        (
            await session.execute(
                query.order_by(Household.name, Household.id)
                .limit(page_size)
                .offset((page - 1) * page_size)
            )
        )
        .scalars()
        .all()
    )
    counts = await repository.household_member_counts(session, [h.id for h in households])
    items = [
        HouseholdOut.model_validate(h).model_copy(update={"member_count": counts.get(h.id, 0)})
        for h in households
    ]
    return HouseholdPage(items=items, total=total, page=page, page_size=page_size)


async def _household_detail(session: SessionDep, household: Household) -> HouseholdDetail:
    today = church_today()
    members = (
        (
            await session.execute(
                select(Member)
                .where(Member.household_id == household.id, Member.deleted_at.is_(None))
                .order_by(Member.last_name, Member.first_name)
            )
        )
        .scalars()
        .all()
    )
    items: list[MemberListItem] = [repository.list_item(m, household, today) for m in members]
    return HouseholdDetail(
        **HouseholdOut.model_validate(household).model_dump(exclude={"member_count"}),
        member_count=len(items),
        members=items,
    )


@router.post("/households", status_code=201)
async def create_household(
    body: HouseholdCreate, session: SessionDep, ctx: ContextDep, actor: WriteMembers
) -> HouseholdDetail:
    household = await service.create_household(session, ctx, actor, body)
    return await _household_detail(session, household)


@router.get("/households/{household_id}")
async def get_household(household_id: int, session: SessionDep, _: ReadMembers) -> HouseholdDetail:
    household = await session.get(Household, household_id)
    if household is None:
        raise not_found("HOUSEHOLD_NOT_FOUND", "Household not found")
    return await _household_detail(session, household)


@router.patch("/households/{household_id}")
async def update_household(
    household_id: int,
    body: HouseholdUpdate,
    session: SessionDep,
    ctx: ContextDep,
    actor: WriteMembers,
) -> HouseholdDetail:
    household = await service.update_household(session, ctx, actor, household_id, body)
    return await _household_detail(session, household)
