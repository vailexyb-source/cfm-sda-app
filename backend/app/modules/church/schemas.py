from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.fields import OptText150, OptText255, Phone, Text150


class ChurchProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    district_name: str | None
    conference_name: str | None
    union_name: str | None
    pastor_name: str | None
    address: str | None
    phone: str | None
    email: str | None
    currency_code: str
    fiscal_year_start_month: int
    member_no_prefix: str
    expiry_alert_days: int
    updated_at: datetime


class ChurchProfileUpdate(BaseModel):
    """PUT: the whole profile (BR-ADM-02). The currency is fixed to TZS (BRL-14)."""

    name: Text150
    district_name: OptText150 = None
    conference_name: OptText150 = None
    union_name: OptText150 = None
    pastor_name: OptText150 = Field(None, description="Signs letters and reports as Mchungaji")
    address: OptText255 = None
    phone: Phone = None
    email: EmailStr | None = None
    fiscal_year_start_month: int = Field(ge=1, le=12)
    member_no_prefix: str = Field(pattern=r"^[A-Z]{2,6}$", description="e.g. MKG → MKG-00001")
    expiry_alert_days: int = Field(ge=1, le=365)


class ChurchOut(BaseModel):
    """Another church: where a member transferred from or to."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    district_name: str | None
    conference_name: str | None
    address: str | None
    phone: str | None
    email: str | None


class ChurchCreate(BaseModel):
    name: Text150
    district_name: OptText150 = None
    conference_name: OptText150 = None
    address: OptText255 = None
    phone: Phone = None
    email: EmailStr | None = None


class ChurchUpdate(BaseModel):
    name: Text150 | None = None
    district_name: OptText150 = None
    conference_name: OptText150 = None
    address: OptText255 = None
    phone: Phone = None
    email: EmailStr | None = None
