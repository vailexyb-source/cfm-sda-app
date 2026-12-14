"""Assets, asset categories and disposals (BR-AST-01..08)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.fields import (
    OptText60,
    OptText100,
    OptText150,
    OptText500,
    OptText2000,
    Text100,
    Text150,
    Text500,
)
from app.modules.assets.models import (
    AcquisitionMethod,
    AssetStatus,
    Condition,
    DisposalMethod,
    DisposalStatus,
    EventType,
    ExpiryType,
)

Amount = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
CategoryCode = Annotated[str, Field(pattern=r"^[A-Z]{2,6}$")]
AssetAction = Literal["edit", "edit_custody", "dispose"]
DisposalAction = Literal["approve", "reject", "complete", "cancel"]
# Status set by hand; PENDING_DISPOSAL and DISPOSED come only from a disposal.
HandStatus = Literal[AssetStatus.ACTIVE, AssetStatus.UNDER_REPAIR, AssetStatus.LOST]


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    is_active: bool


class CategoryCreate(BaseModel):
    code: CategoryCode = Field(description="2-6 capital letters, used in asset tags")
    name: Text100


class CategoryUpdate(BaseModel):
    """The code stays: it is part of the tags already given."""

    name: Text100 | None = None
    is_active: bool | None = None


class AssetFields(BaseModel):
    description: OptText2000 = None
    department_id: int | None = None
    location: OptText150 = None
    serial_no: OptText100 = None
    quantity: int = Field(1, ge=1, le=100000)
    acquisition_date: date | None = None
    supplier_or_donor: OptText150 = None
    cost: Amount | None = None
    custodian_member_id: int | None = None
    condition: Condition = Condition.GOOD
    expiry_date: date | None = Field(None, description="Optional (BR-AST-02)")
    expiry_type: ExpiryType | None = None

    @model_validator(mode="after")
    def _expiry(self) -> "AssetFields":
        if (self.expiry_date is None) != (self.expiry_type is None):
            raise ValueError("give the expiry date and what expires together, or neither")
        return self


class AssetCreate(AssetFields):
    """BR-AST-01: the tag is given from the category."""

    name: Text150
    category_id: int
    acquisition_method: AcquisitionMethod


class AssetUpdate(BaseModel):
    """PATCH: only the fields sent change. Someone looking after the asset (custodian)
    changes only its condition and location. `note` goes with the history entries."""

    name: Text150 | None = None
    description: OptText2000 = None
    department_id: int | None = None
    location: OptText150 = None
    serial_no: OptText100 = None
    quantity: int | None = Field(None, ge=1, le=100000)
    acquisition_date: date | None = None
    acquisition_method: AcquisitionMethod | None = None
    supplier_or_donor: OptText150 = None
    cost: Amount | None = None
    custodian_member_id: int | None = None
    condition: Condition | None = None
    expiry_date: date | None = None
    expiry_type: ExpiryType | None = None
    status: HandStatus | None = None
    note: OptText500 = None


class Ref(BaseModel):
    id: int
    name: str


class DepartmentRef(BaseModel):
    id: int
    name_sw: str
    name_en: str


class AssetListItem(BaseModel):
    id: int
    asset_tag: str
    name: str
    category: Ref
    department: DepartmentRef | None
    location: str | None
    quantity: int
    cost: Decimal | None
    custodian: Ref | None
    condition: Condition
    status: AssetStatus
    expiry_date: date | None
    expiry_type: ExpiryType | None
    # How many days until it expires; negative once expired; None without an expiry.
    expires_in_days: int | None


class AssetList(BaseModel):
    items: list[AssetListItem]
    total_cost: Decimal = Field(description="Sum of the listed assets' cost (BR-AST-07)")
    expiry_alert_days: int


class AssetEventOut(BaseModel):
    id: int
    event_type: EventType
    old_value: str | None
    new_value: str | None
    note: str | None
    event_date: date
    created_by_name: str | None
    created_at: datetime


class DisposalCreate(BaseModel):
    method: DisposalMethod
    reason: Text500
    expected_proceeds: Amount | None = None


class DisposalDecision(BaseModel):
    """Approval needs the board minute (BR-AST-05); a rejection needs a comment."""

    board_minute_ref: OptText60 = None
    comment: OptText500 = None


class DisposalCompletion(BaseModel):
    disposal_date: date
    actual_proceeds: Amount | None = None
    buyer_recipient: OptText150 = None


class DisposalClosing(BaseModel):
    reason: Text500


class DisposalOut(BaseModel):
    id: int
    asset_id: int
    asset_tag: str
    asset_name: str
    method: DisposalMethod
    reason: str
    expected_proceeds: Decimal | None
    status: DisposalStatus
    requested_by_name: str | None
    requested_at: datetime
    decided_by_name: str | None
    decided_at: datetime | None
    decision_comment: str | None
    board_minute_ref: str | None
    disposal_date: date | None
    actual_proceeds: Decimal | None
    buyer_recipient: str | None
    cancel_reason: str | None
    closed_at: datetime | None
    allowed: list[DisposalAction]


class AssetOut(AssetListItem):
    description: str | None
    serial_no: str | None
    acquisition_date: date | None
    acquisition_method: AcquisitionMethod
    supplier_or_donor: str | None
    created_at: datetime
    created_by_name: str | None
    events: list[AssetEventOut]
    disposals: list[DisposalOut]
    allowed: list[AssetAction]
    expiry_alert_days: int
