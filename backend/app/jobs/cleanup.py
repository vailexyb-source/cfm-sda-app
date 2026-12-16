"""Refresh token clean-up (System Design §3.4): daily, 03:30.

A refresh token is kept until a day after it expired: until then a reused, revoked
token still revokes its whole family. After that it is only clutter.
"""

from datetime import date, timedelta

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import utcnow
from app.modules.auth.models import RefreshToken


async def run(session: AsyncSession, today: date) -> str:
    del today  # the cut-off is a moment, not a church day
    result = await session.execute(
        delete(RefreshToken).where(RefreshToken.expires_at < utcnow() - timedelta(days=1))
    )
    await session.commit()
    return f"{getattr(result, 'rowcount', 0)} expired refresh tokens deleted"
