"""Database access for receipting. Step 7 adds batches and receipts here."""

from collections import defaultdict
from collections.abc import Collection, Mapping
from datetime import date
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.finance_config.models import AllocationRule, FundAccount, FundType
from app.modules.receipts.allocation import Allocation, AllocationError, Rule, allocate


def _to_rule(row: AllocationRule, fund_type: FundType) -> Rule:
    return Rule(
        id=row.id,
        fund_account_id=row.fund_account_id,
        fund_type=fund_type,
        percentage=row.percentage,
        receives_remainder=row.receives_remainder,
        effective_from=row.effective_from,
        effective_to=row.effective_to,
    )


async def rules_in_effect(
    session: AsyncSession, category_ids: Collection[int], on: date
) -> dict[int, list[Rule]]:
    """The split rules of each category on ``on`` (the batch's week-ending date)."""
    if not category_ids:
        return {}
    result = await session.execute(
        select(AllocationRule, FundAccount.fund_type)
        .join(FundAccount, FundAccount.id == AllocationRule.fund_account_id)
        .where(
            AllocationRule.income_category_id.in_(category_ids),
            AllocationRule.effective_from <= on,
            or_(AllocationRule.effective_to.is_(None), AllocationRule.effective_to >= on),
        )
        .order_by(AllocationRule.income_category_id, AllocationRule.id)
    )
    rules: dict[int, list[Rule]] = defaultdict(list)
    for row, fund_type in result:
        rules[row.income_category_id].append(_to_rule(row, fund_type))
    return dict(rules)


async def all_rules(session: AsyncSession) -> dict[int, list[Rule]]:
    """Every rule, past and future, by category: for checking rule schedules."""
    result = await session.execute(
        select(AllocationRule, FundAccount.fund_type)
        .join(FundAccount, FundAccount.id == AllocationRule.fund_account_id)
        .order_by(AllocationRule.income_category_id, AllocationRule.id)
    )
    rules: dict[int, list[Rule]] = defaultdict(list)
    for row, fund_type in result:
        rules[row.income_category_id].append(_to_rule(row, fund_type))
    return dict(rules)


async def allocate_lines(
    session: AsyncSession, amounts: Mapping[int, Decimal], on: date
) -> dict[int, list[Allocation]]:
    """Splits the lines of one receipt (income category id → amount) with the rules in
    effect on the batch date. Raises AllocationError (code NO_RULES, …) for a category
    that cannot be split on that date."""
    rules = await rules_in_effect(session, amounts.keys(), on)
    split: dict[int, list[Allocation]] = {}
    for category_id, amount in amounts.items():
        try:
            split[category_id] = allocate(amount, rules.get(category_id, []))
        except AllocationError as err:
            raise AllocationError(err.code, f"income category {category_id}: {err}") from err
    return split
