"""Which month a record counts in (step 11)."""

from datetime import date

from app.modules.periods.guard import batch_month


def test_a_batch_counts_in_the_month_of_its_sabbath() -> None:
    assert batch_month(date(2025, 2, 1)) == (2025, 2)  # a Saturday
    assert batch_month(date(2025, 1, 30)) == (2025, 2)  # Thursday before Sabbath 1 Feb
    assert batch_month(date(2025, 1, 25)) == (2025, 1)
    assert batch_month(date(2024, 12, 29)) == (2025, 1)  # Sunday: next Sabbath is 4 Jan
