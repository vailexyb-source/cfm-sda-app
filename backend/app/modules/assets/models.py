"""Assets, their history and disposals (Database Design §3.4, BR-AST-01..08).

An asset gets a tag from its category (MKG-ELE-0007). Changes of condition, location,
custodian, status and expiry are kept as events (BR-AST-04). A disposal goes REQUESTED
(asset PENDING_DISPOSAL) -> APPROVED -> COMPLETED (asset DISPOSED, never edited again,
BRL-10), or REJECTED / CANCELLED (asset back to the status it had). One disposal at a
time per asset, and none after one completed (generated column under a unique key).
"""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.mysql import TINYINT
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import (
    NOW,
    TABLE_OPTS,
    AuditColumnsMixin,
    BigPK,
    BigUnsigned,
    IntUnsigned,
    Money,
    Timestamp,
    str_enum,
)


class AcquisitionMethod(StrEnum):
    PURCHASE = "PURCHASE"
    DONATION = "DONATION"
    CONSTRUCTION = "CONSTRUCTION"
    OTHER = "OTHER"


class Condition(StrEnum):
    NEW = "NEW"
    GOOD = "GOOD"
    FAIR = "FAIR"
    POOR = "POOR"
    DAMAGED = "DAMAGED"


class ExpiryType(StrEnum):
    WARRANTY = "WARRANTY"
    INSURANCE = "INSURANCE"
    LICENSE = "LICENSE"
    REGISTRATION = "REGISTRATION"
    CERTIFICATE = "CERTIFICATE"
    OTHER = "OTHER"


class AssetStatus(StrEnum):
    ACTIVE = "ACTIVE"
    UNDER_REPAIR = "UNDER_REPAIR"
    LOST = "LOST"
    PENDING_DISPOSAL = "PENDING_DISPOSAL"
    DISPOSED = "DISPOSED"


class EventType(StrEnum):
    CREATED = "CREATED"
    CONDITION = "CONDITION"
    LOCATION = "LOCATION"
    CUSTODIAN = "CUSTODIAN"
    STATUS = "STATUS"
    REPAIR = "REPAIR"
    EXPIRY_RENEWED = "EXPIRY_RENEWED"
    NOTE = "NOTE"


class DisposalMethod(StrEnum):
    SALE = "SALE"
    DONATION = "DONATION"
    SCRAP = "SCRAP"
    WRITE_OFF = "WRITE_OFF"
    THEFT_LOSS = "THEFT_LOSS"
    TRADE_IN = "TRADE_IN"


class DisposalStatus(StrEnum):
    REQUESTED = "REQUESTED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


OPEN_DISPOSAL = (DisposalStatus.REQUESTED, DisposalStatus.APPROVED)


class AssetCategory(Base):
    __tablename__ = "asset_categories"
    __table_args__ = (UniqueConstraint("code", name="uq_asset_categories_code"), TABLE_OPTS)

    id: Mapped[BigPK]
    name: Mapped[str] = mapped_column(String(100))
    code: Mapped[str] = mapped_column(String(20))  # in the asset tag: MKG-ELE-0007
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="1")


class Asset(AuditColumnsMixin, Base):
    __tablename__ = "assets"
    __table_args__ = (
        UniqueConstraint("asset_tag", name="uq_assets_tag"),
        Index("ix_assets_status", "status"),
        Index("ix_assets_expiry", "expiry_date"),
        Index("ix_assets_department", "department_id"),
        Index("ix_assets_custodian", "custodian_member_id"),
        CheckConstraint("cost IS NULL OR cost >= 0", name="cost_not_negative"),
        CheckConstraint("quantity >= 1", name="quantity_positive"),
        # BR-AST-02: an expiry date always says what expires, and only then.
        CheckConstraint("(expiry_date IS NULL) = (expiry_type IS NULL)", name="expiry_type"),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    asset_tag: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    category_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("asset_categories.id"))
    department_id: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("departments.id"))
    location: Mapped[str | None] = mapped_column(String(150))
    serial_no: Mapped[str | None] = mapped_column(String(100))
    quantity: Mapped[int] = mapped_column(IntUnsigned, server_default="1")
    acquisition_date: Mapped[date | None] = mapped_column(Date)
    acquisition_method: Mapped[AcquisitionMethod] = mapped_column(str_enum(AcquisitionMethod))
    supplier_or_donor: Mapped[str | None] = mapped_column(String(150))
    cost: Mapped[Decimal | None] = mapped_column(Money)
    custodian_member_id: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("members.id"))
    condition: Mapped[Condition] = mapped_column(
        str_enum(Condition), server_default=Condition.GOOD.value
    )
    expiry_date: Mapped[date | None] = mapped_column(Date)
    expiry_type: Mapped[ExpiryType | None] = mapped_column(str_enum(ExpiryType))
    status: Mapped[AssetStatus] = mapped_column(
        str_enum(AssetStatus), server_default=AssetStatus.ACTIVE.value
    )


class AssetEvent(Base):
    """History of an asset (BR-AST-04): what changed, from what, to what, and when."""

    __tablename__ = "asset_events"
    __table_args__ = (Index("ix_asset_events_asset", "asset_id", "event_date"), TABLE_OPTS)

    id: Mapped[BigPK]
    asset_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("assets.id"))
    event_type: Mapped[EventType] = mapped_column(str_enum(EventType))
    old_value: Mapped[str | None] = mapped_column(String(255))
    new_value: Mapped[str | None] = mapped_column(String(255))
    note: Mapped[str | None] = mapped_column(String(500))
    event_date: Mapped[date] = mapped_column(Date)
    created_by: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(Timestamp, server_default=NOW)


class AssetDisposal(Base):
    """BR-AST-05: requested, decided by the Pastor (board answer Q6), then completed."""

    __tablename__ = "asset_disposals"
    __table_args__ = (
        UniqueConstraint("asset_id", "active_flag", name="uq_disposals_one_active"),
        Index("ix_disposals_status", "status"),
        CheckConstraint(
            "expected_proceeds IS NULL OR expected_proceeds >= 0", name="expected_not_negative"
        ),
        CheckConstraint(
            "actual_proceeds IS NULL OR actual_proceeds >= 0", name="actual_not_negative"
        ),
        TABLE_OPTS,
    )

    id: Mapped[BigPK]
    asset_id: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("assets.id"))
    method: Mapped[DisposalMethod] = mapped_column(str_enum(DisposalMethod))
    reason: Mapped[str] = mapped_column(String(500))
    expected_proceeds: Mapped[Decimal | None] = mapped_column(Money)
    status: Mapped[DisposalStatus] = mapped_column(
        str_enum(DisposalStatus), server_default=DisposalStatus.REQUESTED.value
    )
    # The asset's status when the disposal was asked for: it returns to it if the
    # disposal is rejected or withdrawn.
    asset_status_before: Mapped[AssetStatus] = mapped_column(str_enum(AssetStatus))
    requested_by: Mapped[int] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    requested_at: Mapped[datetime] = mapped_column(Timestamp, server_default=NOW)
    decided_by: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(Timestamp)
    decision_comment: Mapped[str | None] = mapped_column(String(500))
    board_minute_ref: Mapped[str | None] = mapped_column(String(60))
    disposal_date: Mapped[date | None] = mapped_column(Date)
    actual_proceeds: Mapped[Decimal | None] = mapped_column(Money)
    buyer_recipient: Mapped[str | None] = mapped_column(String(150))
    receipt_id: Mapped[int | None] = mapped_column(BigUnsigned)  # BR-AST-06, not used yet
    # Who completed or withdrew it, and when; why it was withdrawn.
    closed_by: Mapped[int | None] = mapped_column(BigUnsigned, ForeignKey("users.id"))
    closed_at: Mapped[datetime | None] = mapped_column(Timestamp)
    cancel_reason: Mapped[str | None] = mapped_column(String(500))
    # 1 while open or completed: one disposal at a time, and none after completion.
    active_flag: Mapped[int | None] = mapped_column(
        TINYINT,
        Computed("IF(status IN ('REQUESTED', 'APPROVED', 'COMPLETED'), 1, NULL)", persisted=True),
    )
