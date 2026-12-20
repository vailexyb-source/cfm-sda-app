"""Church profile (singleton) and other churches, for transfers (Database Design §3.1, §3.2)."""

from datetime import datetime

from sqlalchemy import CheckConstraint, String, UniqueConstraint
from sqlalchemy.dialects.mysql import CHAR
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import (
    NOW_ON_UPDATE,
    TABLE_OPTS,
    BigPK,
    CreatedAtMixin,
    SmallUnsigned,
    Timestamp,
    TinyUnsigned,
)


class ChurchProfile(Base):
    __tablename__ = "church_profile"
    __table_args__ = (CheckConstraint("id = 1", name="singleton"), TABLE_OPTS)

    id: Mapped[int] = mapped_column(
        TinyUnsigned, primary_key=True, autoincrement=False, server_default="1"
    )
    name: Mapped[str] = mapped_column(String(150))
    district_name: Mapped[str | None] = mapped_column(String(150))  # Mtaa
    conference_name: Mapped[str | None] = mapped_column(String(150))
    union_name: Mapped[str | None] = mapped_column(String(150))
    # Appointed by the Conference; for signature lines (migration 0024).
    pastor_name: Mapped[str | None] = mapped_column(String(150))
    address: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(150))
    logo_path: Mapped[str | None] = mapped_column(String(255))
    currency_code: Mapped[str] = mapped_column(CHAR(3), server_default="TZS")
    fiscal_year_start_month: Mapped[int] = mapped_column(TinyUnsigned, server_default="1")
    member_no_prefix: Mapped[str] = mapped_column(String(10), server_default="MKG")
    expiry_alert_days: Mapped[int] = mapped_column(SmallUnsigned, server_default="30")
    updated_at: Mapped[datetime] = mapped_column(Timestamp, server_default=NOW_ON_UPDATE)


class Church(CreatedAtMixin, Base):
    __tablename__ = "churches"
    __table_args__ = (
        UniqueConstraint("name", "district_name", name="uq_churches_name_district"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    name: Mapped[str] = mapped_column(String(150))
    district_name: Mapped[str | None] = mapped_column(String(150))
    conference_name: Mapped[str | None] = mapped_column(String(150))
    address: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(150))
