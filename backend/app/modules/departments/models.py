"""Departments (Idara), Database Design §3.3.

Positions, terms and appointments are in app.modules.leadership.
"""

from sqlalchemy import Boolean, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import TABLE_OPTS, BigPK, CreatedAtMixin, SmallUnsigned


class Department(CreatedAtMixin, Base):
    __tablename__ = "departments"
    __table_args__ = (UniqueConstraint("code", name="uq_departments_code"), TABLE_OPTS)

    id: Mapped[BigPK]
    code: Mapped[str] = mapped_column(String(30))
    name_sw: Mapped[str] = mapped_column(String(100))
    name_en: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(String(500))
    display_order: Mapped[int] = mapped_column(SmallUnsigned, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="1")
