"""A workbook import between upload and commit (Database Design §9, BR-ADM-04).

The read workbook is kept as JSON while the treasurer reviews it (dates, giver matching).
It holds individual giving, so it is cleared when the import is committed (the batches
then hold the receipts) or discarded; only the counts stay.
"""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import CHAR, JSON, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import (
    TABLE_OPTS,
    BigPK,
    BigUnsigned,
    Money,
    SmallUnsigned,
    Timestamp,
    TimestampsMixin,
    str_enum,
)


class ImportStatus(StrEnum):
    STAGED = "STAGED"
    COMMITTED = "COMMITTED"
    DISCARDED = "DISCARDED"


class ImportJob(TimestampsMixin, Base):
    __tablename__ = "import_jobs"
    __table_args__ = (Index("ix_import_jobs_status", "status"), TABLE_OPTS)

    id: Mapped[BigPK]
    kind: Mapped[str] = mapped_column(String(20))  # HAZINA
    file_name: Mapped[str] = mapped_column(String(255))
    file_sha256: Mapped[str] = mapped_column(CHAR(64))
    status: Mapped[ImportStatus] = mapped_column(
        str_enum(ImportStatus), server_default=ImportStatus.STAGED.value
    )
    content: Mapped[dict[str, Any] | None] = mapped_column(JSON)  # cleared when done
    weeks: Mapped[int] = mapped_column(SmallUnsigned, server_default="0")
    receipts: Mapped[int] = mapped_column(SmallUnsigned, server_default="0")
    total: Mapped[Decimal] = mapped_column(Money, server_default="0")
    batch_ids: Mapped[list[int] | None] = mapped_column(JSON)
    created_by: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    finished_by: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    finished_at: Mapped[datetime | None] = mapped_column(Timestamp)
