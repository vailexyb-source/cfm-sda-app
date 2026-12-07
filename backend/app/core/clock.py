"""Dates in the church's time zone. The server clock and the database run in UTC, but
"today" (ages, the latest allowed date of a record) is the date in Tanzania."""

from datetime import date, datetime
from functools import lru_cache
from zoneinfo import ZoneInfo

from app.core.config import get_settings


@lru_cache
def church_zone() -> ZoneInfo:
    return ZoneInfo(get_settings().tz)


def church_today() -> date:
    return datetime.now(church_zone()).date()
