"""The allocation engine with the split rules as stored in MariaDB (seeded by 0004)."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.modules.finance_config.models import AllocationRule, FundType, IncomeCategory
from app.modules.receipts import repository
from app.modules.receipts.allocation import AllocationError, receipt_totals, schedule_problems

pytestmark = pytest.mark.integration

SABBATH = date(2026, 12, 5)


async def category_ids(session: AsyncSession) -> dict[str, int]:
    rows = await session.execute(select(IncomeCategory.code, IncomeCategory.id))
    return {code: cid for code, cid in rows}


async def test_every_seeded_category_has_a_valid_rule_schedule(conn: AsyncConnection) -> None:
    session = AsyncSession(bind=conn)
    rules = await repository.all_rules(session)
    # API tests add T_... categories, some never given a split; every seeded one has one.
    seeded = {
        cid for code, cid in (await category_ids(session)).items() if not code.startswith("T_")
    }
    assert seeded <= rules.keys()
    assert {cid: schedule_problems(r) for cid, r in rules.items() if schedule_problems(r)} == {}


async def test_splits_a_receipt_like_the_workbook(conn: AsyncConnection) -> None:
    session = AsyncSession(bind=conn)
    ids = await category_ids(session)
    split = await repository.allocate_lines(
        session,
        {ids["SADAKA_PAMOJA"]: Decimal("3500.00"), ids["ZAKA"]: Decimal("12800.00")},
        SABBATH,
    )
    assert [(a.fund_type, a.amount) for a in split[ids["SADAKA_PAMOJA"]]] == [
        (FundType.CONFERENCE, Decimal("2030.00")),
        (FundType.LOCAL, Decimal("1470.00")),
    ]
    totals = receipt_totals(a for shares in split.values() for a in shares)
    assert (totals.total, totals.conference, totals.local) == (
        Decimal("16300.00"),
        Decimal("14830.00"),
        Decimal("1470.00"),
    )


async def test_uses_the_rules_of_the_batch_date(conn: AsyncConnection) -> None:
    """A rule change from 1 Jan 2027 (rolled back): earlier batches keep 58/42."""
    session = AsyncSession(bind=conn)
    sadaka = (await category_ids(session))["SADAKA_PAMOJA"]
    current = (
        (
            await session.execute(
                select(AllocationRule).where(AllocationRule.income_category_id == sadaka)
            )
        )
        .scalars()
        .all()
    )
    change = date(2027, 1, 1)
    for old in current:
        old.effective_to = date(2026, 12, 31)
        session.add(
            AllocationRule(
                income_category_id=sadaka,
                fund_account_id=old.fund_account_id,
                percentage=Decimal("60.00") if not old.receives_remainder else Decimal("40.00"),
                receives_remainder=old.receives_remainder,
                effective_from=change,
            )
        )
    await session.flush()

    assert schedule_problems((await repository.all_rules(session))[sadaka]) == []
    before = await repository.allocate_lines(session, {sadaka: Decimal("1000")}, date(2026, 12, 26))
    after = await repository.allocate_lines(session, {sadaka: Decimal("1000")}, date(2027, 1, 2))
    assert [a.amount for a in before[sadaka]] == [Decimal("580.00"), Decimal("420.00")]
    assert [a.amount for a in after[sadaka]] == [Decimal("600.00"), Decimal("400.00")]


async def test_refuses_a_date_before_the_first_rule(conn: AsyncConnection) -> None:
    session = AsyncSession(bind=conn)
    zaka = (await category_ids(session))["ZAKA"]
    with pytest.raises(AllocationError) as caught:
        await repository.allocate_lines(session, {zaka: Decimal("100")}, date(1999, 12, 25))
    assert caught.value.code == "NO_RULES"
