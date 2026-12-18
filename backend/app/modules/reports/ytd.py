"""Income & Expenditure vs Budget, year to date (BR-RPT-04, BR-BUD-04, BRL-13).

For report month m of the fiscal year, every line shows the actual from the first day of
the fiscal year to the end of the month, the budget to date (annual x m / 12, from the
report month: the workbook always used 7, problem P5) and the variance. Trust income is
listed by fund, local income by fund and named budget line, spending by department.

Salio is the local income less spending to date. In the year that holds the opening
balances' day (G10) it is instead the local opening amounts plus the local income less
spending after that day: the funds' book balance at the month end. Salio Halisi Benki is
the latest balance recorded for each active local account on or before the month end.
"""

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import business_rule
from app.core.security import utcnow
from app.modules.banking.bank_balances import latest_balances
from app.modules.budgets import actuals, fiscal
from app.modules.budgets.models import BudgetLine, LineType
from app.modules.budgets.service import approved_budget, lines_of
from app.modules.church.models import ChurchProfile
from app.modules.departments.models import Department
from app.modules.expenditure import balances
from app.modules.finance_config import opening
from app.modules.finance_config.models import BankAccount, FundAccount, FundType
from app.modules.reports.schemas import (
    BudgetLineYtd,
    BudgetSection,
    BudgetUsed,
    IncomeExpenditureReport,
)

ZERO = Decimal("0.00")
CENT = Decimal("0.01")


def _line(
    code: str | None,
    name_sw: str,
    name_en: str,
    actual: Decimal,
    annual: Decimal,
    months: int,
    *,
    expense: bool,
) -> BudgetLineYtd:
    to_date = (annual * months / 12).quantize(CENT, rounding=ROUND_HALF_UP)
    return BudgetLineYtd(
        code=code,
        name_sw=name_sw,
        name_en=name_en,
        actual=actual,
        budget_annual=annual,
        budget_ytd=to_date,
        variance=(to_date - actual) if expense else (actual - to_date),
    )


def _section(lines: list[BudgetLineYtd]) -> BudgetSection:
    return BudgetSection(
        lines=lines,
        actual=sum((x.actual for x in lines), ZERO),
        budget_annual=sum((x.budget_annual for x in lines), ZERO),
        budget_ytd=sum((x.budget_ytd for x in lines), ZERO),
        variance=sum((x.variance for x in lines), ZERO),
    )


async def income_expenditure(
    session: AsyncSession, year: int, month: int
) -> IncomeExpenditureReport:
    if not (2000 <= year <= 2100 and 1 <= month <= 12):
        raise business_rule("MONTH_INVALID", "Choose a month between 2000 and 2100")
    first_month = await fiscal.start_month(session)
    fiscal_year = fiscal.year_of(date(year, month, 1), first_month)
    months = fiscal.months_of(fiscal_year, first_month)
    elapsed = months.index((year, month)) + 1
    start, through = fiscal.first_day(months[0]), fiscal.last_day((year, month))

    income = await actuals.income_by_fund(session, start, through)
    spent = await actuals.spent_by_department(session, start, through)
    budget = await approved_budget(session, fiscal_year)
    lines: list[BudgetLine] = await lines_of(session, budget.id) if budget else []
    fund_budget = {x.fund_account_id: x.amount for x in lines if x.fund_account_id}
    dept_budget = {x.department_id: x.amount for x in lines if x.department_id}
    named = [x for x in lines if x.line_type == LineType.INCOME and not x.fund_account_id]

    funds = (
        await session.execute(
            select(FundAccount).order_by(FundAccount.display_order, FundAccount.id)
        )
    ).scalars()
    by_type: dict[FundType, list[BudgetLineYtd]] = {FundType.CONFERENCE: [], FundType.LOCAL: []}
    for f in funds:
        got, planned = income.get(f.id, ZERO), fund_budget.get(f.id, ZERO)
        if f.is_active or got or planned:
            by_type[f.fund_type].append(
                _line(f.code, f.name_sw, f.name_en, got, planned, elapsed, expense=False)
            )
    by_type[FundType.LOCAL] += [
        _line(None, x.label or "", x.label or "", ZERO, x.amount, elapsed, expense=False)
        for x in named
    ]
    departments = (
        await session.execute(select(Department).order_by(Department.display_order, Department.id))
    ).scalars()
    expense_lines = [
        _line(
            d.code,
            d.name_sw,
            d.name_en,
            spent.get(d.id, ZERO),
            dept_budget.get(d.id, ZERO),
            elapsed,
            expense=True,
        )
        for d in departments
        if d.is_active or spent.get(d.id) or dept_budget.get(d.id)
    ]
    local, expense = _section(by_type[FundType.LOCAL]), _section(expense_lines)
    balance = local.actual - expense.actual
    start_balances = await opening.load(session)
    cut = start_balances.cut(through)
    if cut is not None and cut >= start - timedelta(days=1):
        balance = (
            start_balances.total(FundType.LOCAL, through)
            + sum(
                (await balances.income_by_fund(session, FundType.LOCAL, through, cut)).values(),
                ZERO,
            )
            - sum((await balances.spent_by_fund(session, through, cut)).values(), ZERO)
        )

    accounts = list(
        (
            await session.execute(
                select(BankAccount.id).where(
                    BankAccount.is_active.is_(True), BankAccount.fund_type == FundType.LOCAL
                )
            )
        ).scalars()
    )
    snapshots = await latest_balances(session, through)
    recorded = [snapshots[a] for a in accounts if a in snapshots]
    bank = sum((s.balance for s in recorded), ZERO) if recorded else None

    profile = await session.get(ChurchProfile, 1)
    if profile is None:
        raise RuntimeError("church_profile row 1 is missing (seeded by migration 0004)")
    return IncomeExpenditureReport(
        year=year,
        month=month,
        church_name=profile.name,
        fiscal_year=fiscal_year,
        fiscal_start=start,
        through=through,
        months_elapsed=elapsed,
        budget=BudgetUsed(
            id=budget.id, revision_no=budget.revision_no, board_minute_ref=budget.board_minute_ref
        )
        if budget
        else None,
        conference=_section(by_type[FundType.CONFERENCE]),
        local=local,
        expense=expense,
        balance=balance,
        bank_balance=bank,
        bank_as_of=max((s.as_of_date for s in recorded), default=None),
        bank_missing=len(accounts) - len(recorded),
        reconciliation_difference=None if bank is None else bank - balance,
        generated_at=utcnow(),
    )
