"""Invariants of the seeded reference data (migration 0004), checked without a database."""

import importlib.util
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from types import ModuleType

import pytest

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"


@pytest.fixture(scope="module")
def seed() -> ModuleType:
    (path,) = VERSIONS.glob("*-0004_reference_data.py")
    spec = importlib.util.spec_from_file_location("seed_0004", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_category_splits_to_exactly_100_percent(seed: ModuleType) -> None:
    totals: dict[str, Decimal] = defaultdict(Decimal)
    for category, _, pct, _ in seed.ALLOCATION_RULES:
        totals[category] += Decimal(pct)
    assert set(totals) == set(seed.CATEGORY_ID), "every income category needs split rules"
    assert all(total == Decimal("100.00") for total in totals.values()), totals


def test_every_category_has_exactly_one_remainder_rule(seed: ModuleType) -> None:
    remainder_rules: dict[str, int] = defaultdict(int)
    for category, _, _, receives_remainder in seed.ALLOCATION_RULES:
        remainder_rules[category] += int(receives_remainder)
    assert all(count == 1 for count in remainder_rules.values()), remainder_rules


def test_combined_offering_is_split_58_conference_42_local(seed: ModuleType) -> None:
    fund_type = {code: ft for code, _, _, ft, _ in seed.FUND_ACCOUNTS}
    rules = {
        fund: Decimal(pct) for cat, fund, pct, _ in seed.ALLOCATION_RULES if cat == "SADAKA_PAMOJA"
    }
    assert rules == {"C_SADAKA_58": Decimal("58.00"), "L_SADAKA_42": Decimal("42.00")}
    assert fund_type["C_SADAKA_58"] == "CONFERENCE"
    assert fund_type["L_SADAKA_42"] == "LOCAL"


def test_tithe_goes_wholly_to_the_conference(seed: ModuleType) -> None:
    rules = [(fund, pct) for cat, fund, pct, _ in seed.ALLOCATION_RULES if cat == "ZAKA"]
    assert rules == [("C_ZAKA", "100.00")]


def test_rules_send_money_to_the_same_side_of_the_grid(seed: ModuleType) -> None:
    grid = {code: group for code, _, _, group in seed.INCOME_CATEGORIES}
    fund_type = {code: ft for code, _, _, ft, _ in seed.FUND_ACCOUNTS}
    for category, fund, _, _ in seed.ALLOCATION_RULES:
        if category == "SADAKA_PAMOJA":  # the one deliberate cross-side split
            continue
        assert grid[category] == fund_type[fund], (category, fund)


def test_references_point_at_seeded_codes(seed: ModuleType) -> None:
    for _, _, _, _, dept in seed.FUND_ACCOUNTS:
        assert dept is None or dept in seed.DEPT_ID
    for category, fund, _, _ in seed.ALLOCATION_RULES:
        assert category in seed.CATEGORY_ID
        assert fund in seed.FUND_ID
    for _, _, roles in seed.PERMISSIONS:
        assert roles, "every permission is held by someone"
        assert set(roles) <= set(seed.ROLE_ID)


def test_codes_are_unique(seed: ModuleType) -> None:
    for rows in (
        seed.DEPARTMENTS,
        seed.FUND_ACCOUNTS,
        seed.INCOME_CATEGORIES,
        seed.ROLES,
        seed.PERMISSIONS,
    ):
        codes = [row[0] for row in rows]
        assert len(codes) == len(set(codes))


def test_admin_has_no_financial_transaction_rights(seed: ModuleType) -> None:
    """Security §4.2: technical administration is separate from money handling."""
    money_prefixes = ("receipts.", "banking.", "vouchers.", "requests.", "budgets.", "giving.")
    admin = {code for code, _, roles in seed.PERMISSIONS if "ADMIN" in roles}
    assert not {p for p in admin if p.startswith(money_prefixes)}
    assert "finance.config" not in admin


def test_split_changes_need_two_people(seed: ModuleType) -> None:
    """Security §4.3: the treasurer proposes, the pastor confirms."""
    holders = {code: set(roles) for code, _, roles in seed.PERMISSIONS}
    assert holders["finance.config"] == {"TREASURER"}
    assert holders["finance.config_approve"] == {"PASTOR"}


def test_seeded_rules_pass_the_allocation_engine(seed: ModuleType) -> None:
    """The engine's own checks (sum, one remainder rule, distinct funds) on the seed."""
    from app.modules.finance_config.models import FundType
    from app.modules.receipts.allocation import Rule, allocate, schedule_problems

    fund_type = {code: FundType(kind) for code, _, _, kind, _ in seed.FUND_ACCOUNTS}
    by_category: dict[str, list[Rule]] = defaultdict(list)
    for i, (category, fund, pct, remainder) in enumerate(seed.ALLOCATION_RULES, start=1):
        by_category[category].append(
            Rule(i, i, fund_type[fund], Decimal(pct), remainder, seed.RULES_FROM)
        )
    assert set(by_category) == {code for code, *_ in seed.INCOME_CATEGORIES}
    for category, rules in by_category.items():
        assert schedule_problems(rules) == [], category
        shares = allocate(Decimal("3500"), rules)
        assert sum(a.amount for a in shares) == Decimal("3500.00"), category
    sadaka = allocate(Decimal("3500"), by_category["SADAKA_PAMOJA"])
    assert [(a.fund_type, a.amount) for a in sadaka] == [
        (FundType.CONFERENCE, Decimal("2030.00")),
        (FundType.LOCAL, Decimal("1470.00")),
    ]
