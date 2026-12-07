"""Allocation engine: splits a receipt line into fund accounts (System Design §3.1).

Pure functions with no database access, so the rules can be tested exhaustively and the
same code serves receipts, the Excel import and (later) previews.

- Each non-remainder rule gets ``amount * percentage / 100`` rounded half-up to the cent;
  the one remainder rule gets what is left, so the shares always add up to the amount
  exactly (BRL-02). For Sadaka ya Pamoja the remainder rule is the 42% local share.
- The rules used are those in effect on the batch's week-ending date; ``effective_to`` is
  inclusive. A rule change therefore never alters receipts already saved (AD-4: the split
  is stored with each line).
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from app.modules.finance_config.models import FundType

CENT = Decimal("0.01")
HUNDRED = Decimal("100.00")
ZERO = Decimal("0.00")


class AllocationError(ValueError):
    """A receipt amount or a rule set the engine refuses. ``code`` is stable for the UI."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code


@dataclass(frozen=True)
class Rule:
    id: int
    fund_account_id: int
    fund_type: FundType  # of the fund account: decides the Conference / local subtotal
    percentage: Decimal
    receives_remainder: bool
    effective_from: date
    effective_to: date | None = None

    def in_effect(self, on: date) -> bool:
        return self.effective_from <= on and (self.effective_to is None or on <= self.effective_to)


@dataclass(frozen=True)
class Allocation:
    rule_id: int
    fund_account_id: int
    fund_type: FundType
    amount: Decimal


@dataclass(frozen=True)
class ReceiptTotals:
    total: Decimal
    conference: Decimal
    local: Decimal


def rules_in_effect(rules: Iterable[Rule], on: date) -> list[Rule]:
    return [r for r in rules if r.in_effect(on)]


def validate_rule_set(rules: Sequence[Rule]) -> None:
    """The rules of one category on one date: percentages from 0.01 to 100.00 that add up to
    exactly 100.00, exactly one remainder rule, and each fund account at most once."""
    if not rules:
        raise AllocationError("NO_RULES", "no split rule is in effect for this category")
    for r in rules:
        if not (ZERO < r.percentage <= HUNDRED) or r.percentage != r.percentage.quantize(CENT):
            raise AllocationError("PERCENTAGE_RANGE", f"rule {r.id}: {r.percentage}")
    total = sum((r.percentage for r in rules), ZERO)
    if total != HUNDRED:
        raise AllocationError("RULES_NOT_100", f"percentages add up to {total}, not 100.00")
    remainder_rules = sum(1 for r in rules if r.receives_remainder)
    if remainder_rules != 1:
        raise AllocationError(
            "REMAINDER_RULE_COUNT", f"{remainder_rules} rules take the remainder; exactly 1 must"
        )
    funds = [r.fund_account_id for r in rules]
    if len(set(funds)) != len(funds):
        raise AllocationError("DUPLICATE_FUND", "a fund account appears in two rules")


def _check_amount(amount: Decimal) -> None:
    if not amount.is_finite() or amount != amount.quantize(CENT):
        raise AllocationError("AMOUNT_PRECISION", f"{amount} is not a whole number of cents")
    if amount <= 0:
        raise AllocationError("AMOUNT_NOT_POSITIVE", f"{amount} must be more than 0")


def allocate(amount: Decimal, rules: Sequence[Rule]) -> list[Allocation]:
    """Splits one receipt line. ``rules`` are those in effect on the batch date."""
    _check_amount(amount)
    validate_rule_set(rules)
    allocations: list[Allocation] = []
    allocated = ZERO
    # Remainder rule last; otherwise keep the given order (stable sort).
    for r in sorted(rules, key=lambda r: r.receives_remainder):
        if r.receives_remainder:
            share = amount - allocated
            if share < 0:  # cannot happen when the percentages add up to 100
                raise AllocationError("REMAINDER_NEGATIVE", f"{amount}: rounding exceeded")
        else:
            share = (amount * r.percentage / HUNDRED).quantize(CENT, rounding=ROUND_HALF_UP)
            allocated += share
        allocations.append(Allocation(r.id, r.fund_account_id, r.fund_type, share.quantize(CENT)))
    return allocations


def receipt_totals(allocations: Iterable[Allocation]) -> ReceiptTotals:
    """The cached totals of a receipt: Conference and local by each fund's type (BRL-04)."""
    conference = local = ZERO
    for a in allocations:
        if a.fund_type is FundType.CONFERENCE:
            conference += a.amount
        else:
            local += a.amount
    return ReceiptTotals(total=conference + local, conference=conference, local=local)


def schedule_problems(rules: Sequence[Rule]) -> list[tuple[date, str]]:
    """Checks every period of one category's rule history. Returns (first day, error code)
    for each period whose rule set is invalid, including a gap between two periods. Days
    before the first rule, and after a last rule that has an end date, are not problems:
    the category is simply not usable then."""
    if not rules:
        return []
    boundaries = {r.effective_from for r in rules}
    boundaries |= {r.effective_to + timedelta(days=1) for r in rules if r.effective_to}
    last_start = max(r.effective_from for r in rules)
    problems: list[tuple[date, str]] = []
    for day in sorted(boundaries):
        active = rules_in_effect(rules, day)
        if not active and day > last_start:
            continue  # retired category
        try:
            validate_rule_set(active)
        except AllocationError as err:
            problems.append((day, err.code))
    return problems
