"""Budgets: prepare, approve, revise and copy (BR-BUD-01..05).

The treasurer prepares a draft: income lines per fund (Conference and local, or a named
line without a fund) and an expense line per department. The pastor approves it with the
board minute; nobody approves a budget they prepared. Afterwards it changes only through
a revision, a copy that is approved in turn and supersedes it. A draft can start from
another year's budget or from what actually came in and went out that year.
"""

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import business_rule, conflict, forbidden, not_found
from app.core.security import utcnow
from app.modules.budgets import actuals, fiscal
from app.modules.budgets.models import Budget, BudgetLine, BudgetStatus, LineType
from app.modules.budgets.schemas import (
    BudgetAction,
    BudgetDetail,
    BudgetLineIn,
    BudgetLineOut,
    BudgetLines,
    BudgetOut,
)
from app.modules.departments.models import Department
from app.modules.finance_config.models import FundAccount, FundType
from app.modules.users.models import User
from app.modules.users.repository import Principal

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
MANAGERS = ("budgets.manage", "budgets.approve")


# --- Who sees what ---------------------------------------------------------------------


def line_scope(principal: Principal) -> set[int] | None:
    """None: every line. Otherwise only the expense lines of these departments (a
    department leader reading with a department-limited reports.financial grant)."""
    if any(principal.has(p) for p in MANAGERS):
        return None
    scope = principal.department_scope("reports.financial")
    if not principal.has("reports.financial"):
        raise forbidden()
    return scope


async def _drafts(session: AsyncSession, years: set[int]) -> set[int]:
    if not years:
        return set()
    rows = await session.execute(
        select(Budget.fiscal_year).where(
            Budget.fiscal_year.in_(years), Budget.status == BudgetStatus.DRAFT
        )
    )
    return set(rows.scalars())


def allowed(principal: Principal, budget: Budget, draft_exists: bool) -> list[BudgetAction]:
    out: list[BudgetAction] = []
    if budget.status == BudgetStatus.DRAFT and principal.has("budgets.manage"):
        out.append("edit")
    if (
        budget.status == BudgetStatus.DRAFT
        and principal.has("budgets.approve")
        and budget.created_by != principal.user_id
    ):
        out.append("approve")
    if (
        budget.status == BudgetStatus.APPROVED
        and principal.has("budgets.manage")
        and not draft_exists
    ):
        out.append("revise")
    return out


# --- Lookups ---------------------------------------------------------------------------


async def require_budget(session: AsyncSession, budget_id: int, *, lock: bool = False) -> Budget:
    query = select(Budget).where(Budget.id == budget_id)
    if lock:
        query = query.with_for_update()
    budget = (await session.execute(query)).scalar_one_or_none()
    if budget is None:
        raise not_found("BUDGET_NOT_FOUND", "Budget not found")
    return budget


async def approved_budget(session: AsyncSession, fiscal_year: int) -> Budget | None:
    return (
        await session.execute(
            select(Budget).where(
                Budget.fiscal_year == fiscal_year, Budget.status == BudgetStatus.APPROVED
            )
        )
    ).scalar_one_or_none()


async def lines_of(session: AsyncSession, budget_id: int) -> list[BudgetLine]:
    return list(
        (
            await session.execute(
                select(BudgetLine).where(BudgetLine.budget_id == budget_id).order_by(BudgetLine.id)
            )
        ).scalars()
    )


async def department_budget(
    session: AsyncSession, fiscal_year: int, department_id: int
) -> Decimal | None:
    """The department's line in the year's approved budget (None: no approved budget)."""
    budget = await approved_budget(session, fiscal_year)
    if budget is None:
        return None
    amount = await session.scalar(
        select(BudgetLine.amount).where(
            BudgetLine.budget_id == budget.id, BudgetLine.department_id == department_id
        )
    )
    return amount if amount is not None else ZERO


# --- Output ----------------------------------------------------------------------------


async def _names(session: AsyncSession, ids: set[int]) -> dict[int, str]:
    if not ids:
        return {}
    rows = await session.execute(select(User.id, User.full_name).where(User.id.in_(ids)))
    return dict(rows.all())


async def _totals(session: AsyncSession, budget_ids: list[int]) -> dict[int, dict[str, Decimal]]:
    out: dict[int, dict[str, Decimal]] = {
        i: {"conference": ZERO, "local": ZERO, "expense": ZERO} for i in budget_ids
    }
    if not budget_ids:
        return out
    rows = await session.execute(
        select(BudgetLine.budget_id, BudgetLine.line_type, FundAccount.fund_type, BudgetLine.amount)
        .outerjoin(FundAccount, FundAccount.id == BudgetLine.fund_account_id)
        .where(BudgetLine.budget_id.in_(budget_ids))
    )
    for budget_id, line_type, fund_type, amount in rows.all():
        if line_type == LineType.EXPENSE:
            key = "expense"
        elif fund_type == FundType.CONFERENCE:
            key = "conference"
        else:  # local funds and named lines without a fund are the church's own income
            key = "local"
        out[budget_id][key] += amount
    return out


async def outs(
    session: AsyncSession, budgets: Sequence[Budget], principal: Principal
) -> list[BudgetOut]:
    if not budgets:
        return []
    names = await _names(
        session,
        {b.created_by for b in budgets} | {b.approved_by for b in budgets if b.approved_by},
    )
    totals = await _totals(session, [b.id for b in budgets])
    drafts = await _drafts(session, {b.fiscal_year for b in budgets})
    hide_totals = line_scope(principal) is not None
    return [
        BudgetOut(
            id=b.id,
            fiscal_year=b.fiscal_year,
            revision_no=b.revision_no,
            status=b.status,
            board_minute_ref=b.board_minute_ref,
            approved_by_name=names.get(b.approved_by) if b.approved_by else None,
            approved_at=b.approved_at,
            notes=b.notes,
            created_by_name=names.get(b.created_by, ""),
            created_at=b.created_at,
            conference_income=ZERO if hide_totals else totals[b.id]["conference"],
            local_income=ZERO if hide_totals else totals[b.id]["local"],
            expense=ZERO if hide_totals else totals[b.id]["expense"],
            allowed=allowed(principal, b, b.fiscal_year in drafts),
        )
        for b in budgets
    ]


async def detail(session: AsyncSession, budget: Budget, principal: Principal) -> BudgetDetail:
    await session.refresh(budget)
    (out,) = await outs(session, [budget], principal)
    scope = line_scope(principal)
    lines = await lines_of(session, budget.id)
    if scope is not None:
        lines = [x for x in lines if x.department_id in scope]
    funds = {
        f.id: f
        for f in (
            await session.execute(
                select(FundAccount).where(
                    FundAccount.id.in_({x.fund_account_id for x in lines if x.fund_account_id})
                )
            )
        ).scalars()
    }
    departments = {
        d.id: d
        for d in (
            await session.execute(
                select(Department).where(
                    Department.id.in_({x.department_id for x in lines if x.department_id})
                )
            )
        ).scalars()
    }
    rows = []
    for x in lines:
        fund = funds.get(x.fund_account_id) if x.fund_account_id else None
        department = departments.get(x.department_id) if x.department_id else None
        named = fund or department
        rows.append(
            BudgetLineOut(
                id=x.id,
                line_type=x.line_type,
                fund_account_id=x.fund_account_id,
                fund_code=fund.code if fund else None,
                fund_type=fund.fund_type if fund else None,
                department_id=x.department_id,
                department_code=department.code if department else None,
                name_sw=named.name_sw if named else x.label or "",
                name_en=named.name_en if named else x.label or "",
                label=x.label,
                amount=x.amount,
                formula=x.formula,
            )
        )
    return BudgetDetail(**out.model_dump(), lines=rows)


# --- Changes ---------------------------------------------------------------------------


async def _next_revision(session: AsyncSession, fiscal_year: int) -> int:
    latest = await session.scalar(
        select(func.max(Budget.revision_no)).where(Budget.fiscal_year == fiscal_year)
    )
    return 0 if latest is None else latest + 1


async def _lock_year(session: AsyncSession, fiscal_year: int) -> list[Budget]:
    """The year's budgets, locked: two drafts or approvals of a year wait in turn."""
    return list(
        (
            await session.execute(
                select(Budget)
                .where(Budget.fiscal_year == fiscal_year)
                .order_by(Budget.revision_no)
                .with_for_update()
            )
        ).scalars()
    )


async def create(
    session: AsyncSession, fiscal_year: int, notes: str | None, user_id: int
) -> Budget:
    year = await _lock_year(session, fiscal_year)
    if any(b.status != BudgetStatus.SUPERSEDED for b in year):
        raise conflict(
            "BUDGET_EXISTS",
            "That year already has a budget: edit its draft, or revise the approved one",
        )
    budget = Budget(
        fiscal_year=fiscal_year,
        revision_no=await _next_revision(session, fiscal_year),
        notes=notes,
        created_by=user_id,
    )
    session.add(budget)
    await session.flush()
    return budget


def _ensure_draft(budget: Budget) -> None:
    if budget.status != BudgetStatus.DRAFT:
        raise conflict("BUDGET_NOT_DRAFT", "Only a draft can be changed: revise it instead")


def _formula(text: str) -> tuple[str, Decimal]:
    _, code, percent = text.split(":")
    return code, Decimal(percent)


async def _checked_lines(
    session: AsyncSession, lines: Sequence[BudgetLineIn]
) -> list[BudgetLineIn]:
    """Validates the lines and works out formula amounts. Returns the lines to store."""
    fund_ids = [x.fund_account_id for x in lines if x.fund_account_id is not None]
    department_ids = [x.department_id for x in lines if x.department_id is not None]
    if len(set(fund_ids)) != len(fund_ids) or len(set(department_ids)) != len(department_ids):
        raise business_rule("BUDGET_LINE_REPEATED", "Each fund and department appears once")
    funds = {
        f.id: f
        for f in (
            await session.execute(select(FundAccount).where(FundAccount.id.in_(fund_ids)))
        ).scalars()
    }
    departments = set(
        (
            await session.execute(select(Department.id).where(Department.id.in_(department_ids)))
        ).scalars()
    )
    for number, x in enumerate(lines, start=1):
        bad = (
            (x.line_type == LineType.EXPENSE and (x.department_id is None or x.fund_account_id))
            or (x.line_type == LineType.INCOME and x.department_id is not None)
            or (x.line_type == LineType.INCOME and x.fund_account_id is None and not x.label)
            or (x.fund_account_id is not None and x.fund_account_id not in funds)
            or (x.department_id is not None and x.department_id not in departments)
            or (x.formula is not None and x.line_type != LineType.INCOME)
        )
        if bad:
            raise business_rule(
                "BUDGET_LINE_INVALID",
                "Income lines name a fund (or a label); expense lines a department",
                f"Line {number}",
                extra={"line": number},
            )
    # Formula lines: n% of another fund's (non-formula) income line.
    by_code = {
        funds[x.fund_account_id].code: x
        for x in lines
        if x.fund_account_id is not None and x.formula is None
    }
    out = []
    for number, x in enumerate(lines, start=1):
        if x.formula is not None:
            code, percent = _formula(x.formula)
            base = by_code.get(code)
            if base is None or base.line_type != LineType.INCOME:
                raise business_rule(
                    "BUDGET_FORMULA_INVALID",
                    "A formula takes a percentage of another fund's income line",
                    f"Line {number}: {code}",
                    extra={"line": number},
                )
            amount = (base.amount * percent / 100).quantize(CENT, rounding=ROUND_HALF_UP)
            x = x.model_copy(update={"amount": amount})
        out.append(x)
    return out


async def _replace_lines(
    session: AsyncSession, budget: Budget, lines: Sequence[BudgetLineIn]
) -> None:
    await session.execute(delete(BudgetLine).where(BudgetLine.budget_id == budget.id))
    session.add_all(
        BudgetLine(
            budget_id=budget.id,
            line_type=x.line_type,
            fund_account_id=x.fund_account_id,
            department_id=x.department_id,
            label=None if x.fund_account_id or x.department_id else x.label,
            amount=x.amount,
            formula=x.formula,
        )
        for x in lines
    )
    await session.flush()


async def save_lines(session: AsyncSession, budget: Budget, body: BudgetLines) -> None:
    _ensure_draft(budget)
    await _replace_lines(session, budget, await _checked_lines(session, body.lines))
    budget.notes = body.notes
    await session.flush()


async def approve(session: AsyncSession, budget: Budget, principal: Principal, minute: str) -> None:
    year = await _lock_year(session, budget.fiscal_year)
    _ensure_draft(budget)
    if budget.created_by == principal.user_id:
        raise business_rule("SELF_APPROVAL_FORBIDDEN", "Someone else approves your budget")
    if not await lines_of(session, budget.id):
        raise business_rule("BUDGET_EMPTY", "Add the budget lines before approving")
    for old in year:
        if old.status == BudgetStatus.APPROVED:
            old.status = BudgetStatus.SUPERSEDED
    await session.flush()  # one approved budget a year: the old one steps aside first
    budget.status = BudgetStatus.APPROVED
    budget.board_minute_ref = minute
    budget.approved_by = principal.user_id
    budget.approved_at = utcnow()
    await session.flush()


async def revise(session: AsyncSession, budget: Budget, user_id: int) -> Budget:
    """A draft copy of the approved budget, to change and approve in turn (BR-BUD-02)."""
    year = await _lock_year(session, budget.fiscal_year)
    if budget.status != BudgetStatus.APPROVED:
        raise conflict("BUDGET_NOT_APPROVED", "Only the approved budget is revised")
    if any(b.status == BudgetStatus.DRAFT for b in year):
        raise conflict("BUDGET_DRAFT_EXISTS", "A revision of this year is already in draft")
    revision = Budget(
        fiscal_year=budget.fiscal_year,
        revision_no=await _next_revision(session, budget.fiscal_year),
        notes=budget.notes,
        created_by=user_id,
    )
    session.add(revision)
    await session.flush()
    session.add_all(
        BudgetLine(
            budget_id=revision.id,
            line_type=x.line_type,
            fund_account_id=x.fund_account_id,
            department_id=x.department_id,
            label=x.label,
            amount=x.amount,
            formula=x.formula,
        )
        for x in await lines_of(session, budget.id)
    )
    await session.flush()
    return revision


async def copy_from(session: AsyncSession, budget: Budget, source: str, year: int) -> None:
    """Fills a draft from another year's budget or actuals (BR-BUD-05)."""
    _ensure_draft(budget)
    active_funds = set(
        (
            await session.execute(select(FundAccount.id).where(FundAccount.is_active.is_(True)))
        ).scalars()
    )
    active_departments = set(
        (
            await session.execute(select(Department.id).where(Department.is_active.is_(True)))
        ).scalars()
    )
    lines: list[BudgetLineIn] = []
    if source == "budget":
        from_budget = (
            await approved_budget(session, year)
            or (
                await session.execute(
                    select(Budget)
                    .where(Budget.fiscal_year == year)
                    .order_by(Budget.revision_no.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
        )
        if from_budget is None or from_budget.id == budget.id:
            raise not_found("BUDGET_NOT_FOUND", "That year has no budget to copy")
        for x in await lines_of(session, from_budget.id):
            if (x.fund_account_id and x.fund_account_id not in active_funds) or (
                x.department_id and x.department_id not in active_departments
            ):
                continue  # a fund or department since retired
            lines.append(
                BudgetLineIn(
                    line_type=x.line_type,
                    fund_account_id=x.fund_account_id,
                    department_id=x.department_id,
                    label=x.label,
                    amount=x.amount,
                    formula=x.formula,
                )
            )
    else:
        months = fiscal.months_of(year, await fiscal.start_month(session))
        first, last = fiscal.first_day(months[0]), fiscal.last_day(months[-1])
        income = await actuals.income_by_fund(session, first, last)
        spent = await actuals.spent_by_department(session, first, last)
        lines += [
            BudgetLineIn(line_type=LineType.INCOME, fund_account_id=fund_id, amount=amount)
            for fund_id, amount in sorted(income.items())
            if fund_id in active_funds and amount > 0
        ]
        lines += [
            BudgetLineIn(line_type=LineType.EXPENSE, department_id=department_id, amount=amount)
            for department_id, amount in sorted(spent.items())
            if department_id in active_departments and amount > 0
        ]
    await _replace_lines(session, budget, await _checked_lines(session, lines))
