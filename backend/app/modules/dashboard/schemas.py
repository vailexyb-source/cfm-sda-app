"""The dashboard (BR-RPT-12): money at a glance, the user's to-do list, membership."""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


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
]


class Todo(BaseModel):
    key: TodoKey
    count: int


class Membership(BaseModel):
    active: int = Field(description="Members with status ACTIVE")
    non_members: int = Field(description="Adherents, children and regular visitors")


class Dashboard(BaseModel):
    today: date
    money: Money | None = Field(description="Only for whole-church financial report readers")
    todo: list[Todo] = Field(description="Only the kinds of work this user can do")
    membership: Membership | None = Field(description="Only with members.read")
