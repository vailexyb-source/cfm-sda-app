"""Allocation engine (System Design §3.1; BRS BRL-02, BRL-14)."""

from datetime import date
from decimal import Decimal

import pytest

from app.modules.finance_config.models import FundType
from app.modules.receipts.allocation import (
    AllocationError,
    Rule,
    allocate,
    receipt_totals,
    rules_in_effect,
    schedule_problems,
    validate_rule_set,
)

D = Decimal
START = date(2000, 1, 1)
CONF, LOCAL = FundType.CONFERENCE, FundType.LOCAL


def rule(
    rule_id: int,
    fund: int,
    pct: str,
    *,
    remainder: bool = False,
    fund_type: FundType = CONF,
    start: date = START,
    end: date | None = None,
) -> Rule:
    return Rule(
        id=rule_id,
        fund_account_id=fund,
        fund_type=fund_type,
        percentage=D(pct),
        receives_remainder=remainder,
        effective_from=start,
        effective_to=end,
    )


TITHE = [rule(1, 10, "100.00", remainder=True)]
SADAKA = [rule(2, 20, "58.00"), rule(3, 30, "42.00", remainder=True, fund_type=LOCAL)]


def amounts(allocations: list) -> list[Decimal]:  # type: ignore[type-arg]
    return [a.amount for a in allocations]


class TestAllocate:
    def test_whole_category_to_one_fund(self) -> None:
        [only] = allocate(D("12800.00"), TITHE)
        assert (only.rule_id, only.fund_account_id, only.amount) == (1, 10, D("12800.00"))

    def test_combined_offering_58_42_matches_the_workbook_example(self) -> None:
        # System Design §3.1: 3,500.00 → Conference 2,030.00, Local 1,470.00.
        assert amounts(allocate(D("3500"), SADAKA)) == [D("2030.00"), D("1470.00")]

    def test_rounding_remainder_goes_to_the_local_share(self) -> None:
        # 0.58 * 1,000.01 = 580.0058 → 580.01; the local share takes what is left.
        conference, local = allocate(D("1000.01"), SADAKA)
        assert conference.amount == D("580.01")
        assert local.amount == D("420.00")

    def test_half_cent_rounds_up(self) -> None:
        # 0.58 * 0.25 = 0.145 → 0.15 (ROUND_HALF_UP, not banker's rounding).
        assert amounts(allocate(D("0.25"), SADAKA)) == [D("0.15"), D("0.10")]

    def test_remainder_rule_is_computed_last_whatever_the_order(self) -> None:
        reversed_rules = list(reversed(SADAKA))
        assert [a.rule_id for a in allocate(D("100"), reversed_rules)] == [2, 3]

    def test_three_way_split_never_loses_a_cent(self) -> None:
        rules = [rule(1, 1, "33.33"), rule(2, 2, "33.33"), rule(3, 3, "33.34", remainder=True)]
        result = allocate(D("100.00"), rules)
        assert amounts(result) == [D("33.33"), D("33.33"), D("33.34")]

    @pytest.mark.parametrize(
        "rules",
        [
            SADAKA,
            [rule(1, 1, "33.33"), rule(2, 2, "33.33"), rule(3, 3, "33.34", remainder=True)],
            [rule(1, 1, "50.00"), rule(2, 2, "49.99"), rule(3, 3, "0.01", remainder=True)],
            [rule(1, 1, "0.01"), rule(2, 2, "99.99", remainder=True)],
        ],
    )
    def test_shares_always_add_up_and_are_never_negative(self, rules: list[Rule]) -> None:
        # Every amount from 0.01 to 30.00, then a spread of larger ones.
        cents = [*range(1, 3001), *range(3001, 10_000_000, 9_973)]
        for c in cents:
            amount = D(c) / 100
            result = amounts(allocate(amount, rules))
            assert sum(result) == amount, amount
            assert all(a >= 0 for a in result), (amount, result)
            assert all(a == a.quantize(D("0.01")) for a in result), amount

    def test_largest_amount_the_database_holds(self) -> None:
        amount = D("999999999999.99")  # DECIMAL(14,2)
        assert sum(amounts(allocate(amount, SADAKA))) == amount

    @pytest.mark.parametrize("amount", ["0", "0.00", "-5.00"])
    def test_rejects_zero_and_negative_amounts(self, amount: str) -> None:
        # BRL-14: no negative amounts; an empty cell is no line at all.
        with pytest.raises(AllocationError, match="AMOUNT_NOT_POSITIVE"):
            allocate(D(amount), SADAKA)

    def test_rejects_fractions_of_a_cent(self) -> None:
        with pytest.raises(AllocationError, match="AMOUNT_PRECISION"):
            allocate(D("10.005"), SADAKA)

    def test_rejects_non_finite_amounts(self) -> None:
        with pytest.raises(AllocationError, match="AMOUNT_PRECISION"):
            allocate(D("NaN"), SADAKA)

    def test_refuses_an_invalid_rule_set(self) -> None:
        with pytest.raises(AllocationError, match="RULES_NOT_100"):
            allocate(D("100"), [rule(1, 1, "58.00", remainder=True)])


class TestValidateRuleSet:
    def test_accepts_the_seeded_shapes(self) -> None:
        validate_rule_set(TITHE)
        validate_rule_set(SADAKA)

    @pytest.mark.parametrize(
        ("rules", "code"),
        [
            ([], "NO_RULES"),
            ([rule(1, 1, "58.00"), rule(2, 2, "41.99", remainder=True)], "RULES_NOT_100"),
            ([rule(1, 1, "58.00"), rule(2, 2, "42.00")], "REMAINDER_RULE_COUNT"),
            (
                [rule(1, 1, "58.00", remainder=True), rule(2, 2, "42.00", remainder=True)],
                "REMAINDER_RULE_COUNT",
            ),
            ([rule(1, 1, "50.00"), rule(2, 1, "50.00", remainder=True)], "DUPLICATE_FUND"),
            ([rule(1, 1, "0.00"), rule(2, 2, "100.00", remainder=True)], "PERCENTAGE_RANGE"),
            ([rule(1, 1, "100.001", remainder=True)], "PERCENTAGE_RANGE"),
        ],
    )
    def test_rejects(self, rules: list[Rule], code: str) -> None:
        with pytest.raises(AllocationError) as caught:
            validate_rule_set(rules)
        assert caught.value.code == code


class TestEffectiveDates:
    OLD = (
        rule(1, 20, "60.00", end=date(2026, 6, 30)),
        rule(2, 30, "40.00", remainder=True, fund_type=LOCAL, end=date(2026, 6, 30)),
    )
    NEW = (
        rule(3, 20, "58.00", start=date(2026, 7, 1)),
        rule(4, 30, "42.00", remainder=True, fund_type=LOCAL, start=date(2026, 7, 1)),
    )

    def test_picks_the_rules_of_the_batch_date(self) -> None:
        rules = self.OLD + self.NEW
        assert [r.id for r in rules_in_effect(rules, date(2026, 6, 27))] == [1, 2]
        assert [r.id for r in rules_in_effect(rules, date(2026, 7, 4))] == [3, 4]

    def test_effective_to_is_inclusive(self) -> None:
        assert [r.id for r in rules_in_effect(self.OLD + self.NEW, date(2026, 6, 30))] == [1, 2]
        assert [r.id for r in rules_in_effect(self.OLD + self.NEW, date(2026, 7, 1))] == [3, 4]

    def test_before_the_first_rule_nothing_applies(self) -> None:
        assert rules_in_effect(self.NEW, date(2026, 6, 30)) == []

    def test_a_change_is_not_retroactive(self) -> None:
        # Same amount, a week either side of the change.
        before = allocate(D("1000"), rules_in_effect(self.OLD + self.NEW, date(2026, 6, 27)))
        after = allocate(D("1000"), rules_in_effect(self.OLD + self.NEW, date(2026, 7, 4)))
        assert amounts(before) == [D("600.00"), D("400.00")]
        assert amounts(after) == [D("580.00"), D("420.00")]


class TestSchedule:
    def test_a_clean_change_has_no_problems(self) -> None:
        assert schedule_problems(TestEffectiveDates.OLD + TestEffectiveDates.NEW) == []

    def test_overlapping_periods_are_reported(self) -> None:
        overlapping = [
            *TestEffectiveDates.OLD,
            rule(3, 20, "58.00", start=date(2026, 6, 1)),
            rule(4, 30, "42.00", remainder=True, fund_type=LOCAL, start=date(2026, 6, 1)),
        ]
        problems = schedule_problems(overlapping)
        assert problems[0] == (date(2026, 6, 1), "RULES_NOT_100")

    def test_a_gap_after_the_first_rule_is_reported(self) -> None:
        late = (
            rule(3, 20, "58.00", start=date(2026, 7, 8)),
            rule(4, 30, "42.00", remainder=True, fund_type=LOCAL, start=date(2026, 7, 8)),
        )
        assert schedule_problems(TestEffectiveDates.OLD + late) == [(date(2026, 7, 1), "NO_RULES")]

    def test_an_end_date_without_a_successor_is_allowed(self) -> None:
        # A category can be retired; receipts after that date are refused (NO_RULES).
        assert schedule_problems(list(TestEffectiveDates.OLD)) == []


class TestReceiptTotals:
    def test_splits_by_the_fund_type_of_each_allocation(self) -> None:
        lines = allocate(D("3500"), SADAKA) + allocate(D("12800"), TITHE)
        totals = receipt_totals(lines)
        assert totals.total == D("16300.00")
        assert totals.conference == D("2030.00") + D("12800.00")
        assert totals.local == D("1470.00")
        assert totals.total == totals.conference + totals.local

    def test_empty_receipt(self) -> None:
        totals = receipt_totals([])
        assert (totals.total, totals.conference, totals.local) == (D("0.00"),) * 3
