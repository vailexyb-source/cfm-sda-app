"""The opening balances' cut-off rule (G10)."""

from datetime import date
from decimal import Decimal

from app.modules.finance_config.models import FundType
from app.modules.finance_config.opening import Opening

DAY = date(2026, 12, 31)
OPENING = Opening(
    as_of=DAY,
    amounts={1: Decimal("100.00"), 2: Decimal("40.00"), 3: Decimal("-5.00")},
    types={1: FundType.LOCAL, 2: FundType.CONFERENCE, 3: FundType.LOCAL},
)


def test_without_opening_balances_everything_counts() -> None:
    none = Opening()
    assert none.cut() is None
    assert none.cut(DAY) is None
    assert none.of(1) == Decimal("0.00")
    assert none.total(FundType.LOCAL) == Decimal("0.00")


def test_from_the_day_on_only_later_movements_count_on_top_of_the_opening() -> None:
    assert OPENING.cut() == DAY
    assert OPENING.cut(DAY) == DAY
    assert OPENING.cut(date(2027, 3, 1)) == DAY
    assert OPENING.of(1, date(2027, 1, 1)) == Decimal("100.00")
    assert OPENING.of(9) == Decimal("0.00")
    assert OPENING.total(FundType.LOCAL) == Decimal("95.00")
    assert OPENING.total(FundType.CONFERENCE) == Decimal("40.00")


def test_a_balance_before_the_day_ignores_the_opening() -> None:
    before = date(2026, 12, 30)
    assert OPENING.cut(before) is None
    assert OPENING.of(1, before) == Decimal("0.00")
    assert OPENING.total(FundType.LOCAL, before) == Decimal("0.00")
