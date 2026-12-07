"""/church-profile (BR-ADM-02) and /churches: other churches, for transfers in and out."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.core import audit
from app.core.errors import conflict, not_found
from app.core.models import NumberSequence
from app.core.text import like_escape
from app.modules.auth.dependencies import ContextDep, PrincipalDep, SessionDep, require
from app.modules.church.models import Church, ChurchProfile
from app.modules.church.schemas import (
    ChurchCreate,
    ChurchOut,
    ChurchProfileOut,
    ChurchProfileUpdate,
    ChurchUpdate,
)
from app.modules.users.repository import Principal

router = APIRouter(tags=["church"])

ManageSettings = Annotated[Principal, Depends(require("settings.manage"))]
ReadMembers = Annotated[Principal, Depends(require("members.read"))]
WriteMembers = Annotated[Principal, Depends(require("members.write"))]


def _profile_snapshot(profile: ChurchProfile) -> dict[str, Any]:
    return ChurchProfileOut.model_validate(profile).model_dump(mode="json", exclude={"updated_at"})


async def _profile(session: SessionDep) -> ChurchProfile:
    profile = await session.get(ChurchProfile, 1)
    if profile is None:  # seeded by migration 0004
        raise not_found("CHURCH_PROFILE_MISSING", "Church profile missing: run migrations")
    return profile


@router.get("/church-profile")
async def get_church_profile(session: SessionDep, _: PrincipalDep) -> ChurchProfileOut:
    return ChurchProfileOut.model_validate(await _profile(session))


@router.put("/church-profile")
async def update_church_profile(
    body: ChurchProfileUpdate, session: SessionDep, ctx: ContextDep, actor: ManageSettings
) -> ChurchProfileOut:
    profile = await _profile(session)
    before = _profile_snapshot(profile)
    for field, value in body.model_dump().items():
        setattr(profile, field, str(value) if field == "email" and value else value)
    # Member numbers are issued from number_sequences: keep its prefix in step.
    await session.execute(
        update(NumberSequence)
        .where(NumberSequence.code == "MEMBER")
        .values(prefix=f"{body.member_no_prefix}-")
    )
    audit.record(
        session,
        ctx,
        action="UPDATE",
        entity_type="church_profile",
        entity_id=1,
        user_id=actor.user_id,
        before=before,
        after=_profile_snapshot(profile),
    )
    await session.commit()
    await session.refresh(profile)
    return ChurchProfileOut.model_validate(profile)


@router.get("/churches")
async def list_churches(
    session: SessionDep,
    _: ReadMembers,
    q: Annotated[str | None, Query(max_length=60)] = None,
) -> list[ChurchOut]:
    query = select(Church).order_by(Church.name, Church.district_name)
    if q and q.strip():
        query = query.where(Church.name.like(f"%{like_escape(q.strip())}%"))
    return [ChurchOut.model_validate(c) for c in (await session.execute(query)).scalars()]


@router.post("/churches", status_code=201)
async def create_church(
    body: ChurchCreate, session: SessionDep, ctx: ContextDep, actor: WriteMembers
) -> ChurchOut:
    church = Church(**body.model_dump(mode="json"))
    session.add(church)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise conflict("CHURCH_EXISTS", "A church with this name and district exists") from exc
    out = ChurchOut.model_validate(church)
    audit.record(
        session,
        ctx,
        action="CREATE",
        entity_type="church",
        entity_id=church.id,
        user_id=actor.user_id,
        after=out.model_dump(mode="json"),
    )
    await session.commit()
    return out


@router.patch("/churches/{church_id}")
async def update_church(
    church_id: int, body: ChurchUpdate, session: SessionDep, ctx: ContextDep, actor: WriteMembers
) -> ChurchOut:
    church = await session.get(Church, church_id)
    if church is None:
        raise not_found("CHURCH_NOT_FOUND", "Church not found")
    before = ChurchOut.model_validate(church).model_dump(mode="json")
    changes = body.model_dump(mode="json", exclude_unset=True)
    if changes.get("name", "") is None:
        changes.pop("name")  # name cannot be cleared
    for field, value in changes.items():
        setattr(church, field, value)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise conflict("CHURCH_EXISTS", "A church with this name and district exists") from exc
    out = ChurchOut.model_validate(church)
    audit.record(
        session,
        ctx,
        action="UPDATE",
        entity_type="church",
        entity_id=church.id,
        user_id=actor.user_id,
        before=before,
        after=out.model_dump(mode="json"),
    )
    await session.commit()
    return out
