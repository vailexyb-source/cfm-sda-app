"""The dashboard (BR-RPT-12): money at a glance, the user's to-do list, membership."""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.assets.schemas import AssetListItem


class PeriodTotals(BaseModel):
    period: Literal["week", "month", "year"]
    first: date
    last: date
    conference: Decimal = Field(description="Posted trust (Conference) income")
    local: Decimal = Field(description="Posted local income")
    spent: Decimal = Field(description="Posted vouchers less money returned")


class MonthTotals(BaseModel):
    year: int
    month: int
    conference: Decimal
    local: Decimal
    spent: Decimal


class Money(BaseModel):
    periods: list[PeriodTotals] = Field(description="This week, this month, fiscal year to date")
    trend: list[MonthTotals] = Field(description="The last 12 months, oldest first")


TodoKey = Literal[
    "requests",
    "vouchers_approve",
    "vouchers_post",
    "batches_verify",
    "batches_post",
    "split_proposals",
    "budgets_approve",
    "disposals_approve",
    "disposals_complete",
]


class Todo(BaseModel):
    key: TodoKey
    count: int


class Membership(BaseModel):
    active: int = Field(description="Members with status ACTIVE")
    non_members: int = Field(description="Adherents, children and regular visitors")


class AssetAlerts(BaseModel):
    """BR-AST-03: assets whose expiry is within the church's alert days, or past (never
    those without an expiry, BRL-11; never disposed ones)."""

    alert_days: int
    expired: int
    expiring: int
    items: list[AssetListItem] = Field(description="The soonest first, at most 10")


class Dashboard(BaseModel):
    today: date
    money: Money | None = Field(description="Only for whole-church financial report readers")
    todo: list[Todo] = Field(description="Only the kinds of work this user can do")
    membership: Membership | None = Field(description="Only with members.read")
    asset_alerts: AssetAlerts | None = Field(
        description="Only with assets.read, in the reader's scope (whole register, own "
        "department, or the assets in their care)"
    )
