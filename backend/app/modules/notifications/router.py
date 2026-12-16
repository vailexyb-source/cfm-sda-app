"""/notifications: the signed-in user's own notifications, newest first."""

from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, select, update

from app.core.errors import not_found
from app.core.security import utcnow
from app.modules.auth.dependencies import PrincipalDep, SessionDep
from app.modules.notifications.models import Notification
from app.modules.notifications.schemas import NotificationList, NotificationOut

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=NotificationList)
async def mine(
    session: SessionDep,
    me: PrincipalDep,
    unread_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> NotificationList:
    query = select(Notification).where(Notification.user_id == me.user_id)
    if unread_only:
        query = query.where(Notification.read_at.is_(None))
    rows = await session.execute(
        query.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit)
    )
    unread = await session.scalar(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == me.user_id, Notification.read_at.is_(None))
    )
    return NotificationList(
        items=[NotificationOut.model_validate(n, from_attributes=True) for n in rows.scalars()],
        unread=unread or 0,
    )


@router.post("/{notification_id}/read", response_model=NotificationOut)
async def mark_read(session: SessionDep, me: PrincipalDep, notification_id: int) -> NotificationOut:
    found = await session.get(Notification, notification_id)
    if found is None or found.user_id != me.user_id:
        raise not_found("NOTIFICATION_NOT_FOUND", "Notification not found")
    if found.read_at is None:
        found.read_at = utcnow()
        await session.commit()
        await session.refresh(found)
    return NotificationOut.model_validate(found, from_attributes=True)


@router.post("/read-all", status_code=204)
async def mark_all_read(session: SessionDep, me: PrincipalDep) -> None:
    await session.execute(
        update(Notification)
        .where(Notification.user_id == me.user_id, Notification.read_at.is_(None))
        .values(read_at=utcnow())
    )
    await session.commit()
