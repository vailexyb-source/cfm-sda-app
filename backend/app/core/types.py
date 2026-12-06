"""Shared column types and mixins, following the Database Design §1 principles.

- Primary keys: BIGINT UNSIGNED AUTO_INCREMENT (foreign keys must use the same type).
- Money: DECIMAL(14,2), never float.
- Timestamps: DATETIME(6) in UTC, defaulted by the database.
"""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any

from sqlalchemy import Enum, text
from sqlalchemy.dialects.mysql import (
    BIGINT,
    DATETIME,
    DECIMAL,
    INTEGER,
    SMALLINT,
    TINYINT,
)
from sqlalchemy.orm import Mapped, mapped_column

# --- Column types -------------------------------------------------------------------

BigUnsigned = BIGINT(unsigned=True)
IntUnsigned = INTEGER(unsigned=True)
SmallUnsigned = SMALLINT(unsigned=True)
TinyUnsigned = TINYINT(unsigned=True)
Money = DECIMAL(14, 2)
Percent = DECIMAL(5, 2)
Timestamp = DATETIME(fsp=6)

NOW = text("CURRENT_TIMESTAMP(6)")
NOW_ON_UPDATE = text("CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6)")

# Every table: InnoDB, utf8mb4 (Database Design header).
TABLE_OPTS: dict[str, Any] = {
    "mysql_engine": "InnoDB",
    "mysql_charset": "utf8mb4",
    "mysql_collate": "utf8mb4_unicode_ci",
}


def str_enum(enum_cls: type[StrEnum]) -> Enum:
    """Native MariaDB ENUM storing the members' values (not their names)."""
    return Enum(
        enum_cls,
        values_callable=lambda e: [m.value for m in e],
        native_enum=True,
        validate_strings=True,
        create_constraint=False,
        length=max(len(m.value) for m in enum_cls),
    )


# --- Annotated column shortcuts -----------------------------------------------------

BigPK = Annotated[int, mapped_column(BigUnsigned, primary_key=True, autoincrement=True)]
MoneyAmount = Annotated[Decimal, mapped_column(Money)]


class CreatedAtMixin:
    created_at: Mapped[datetime] = mapped_column(Timestamp, server_default=NOW)


class TimestampsMixin(CreatedAtMixin):
    updated_at: Mapped[datetime] = mapped_column(Timestamp, server_default=NOW_ON_UPDATE)


class AuditColumnsMixin(TimestampsMixin):
    """created_at / updated_at / created_by / updated_by (no FK, as in the reference DDL)."""

    created_by: Mapped[int | None] = mapped_column(BigUnsigned)
    updated_by: Mapped[int | None] = mapped_column(BigUnsigned)
