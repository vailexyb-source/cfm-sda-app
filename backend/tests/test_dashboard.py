"""Dashboard month arithmetic (no database)."""

from app.modules.dashboard.service import _shift


def test_shift_months_across_years() -> None:
    assert _shift((2026, 12), -11) == (2026, 1)
    assert _shift((2026, 3), -11) == (2025, 4)
    assert _shift((2026, 12), 1) == (2027, 1)
    assert _shift((2026, 1), 0) == (2026, 1)
