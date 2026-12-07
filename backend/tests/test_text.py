import pytest

from app.core.text import clean, like_escape, normalize_phone


@pytest.mark.parametrize(
    ("raw", "stored"),
    [
        ("0712 345 678", "+255712345678"),
        ("712345678", "+255712345678"),
        ("+255 712-345-678", "+255712345678"),
        ("255712345678", "+255712345678"),
        ("00255712345678", "+255712345678"),
        ("(022) 211 0000", "+255222110000"),
        ("+254 712 345678", "+254712345678"),
        ("  ", None),
        (None, None),
    ],
)
def test_normalize_phone(raw: str | None, stored: str | None) -> None:
    assert normalize_phone(raw) == stored


@pytest.mark.parametrize("raw", ["12345", "call me", "+", "0712-ABC-678", "1" * 16])
def test_normalize_phone_rejects(raw: str) -> None:
    with pytest.raises(ValueError, match="phone"):
        normalize_phone(raw)


def test_clean_collapses_spaces() -> None:
    assert clean("  Familia   ya  Juma ") == "Familia ya Juma"
    assert clean("") is None


def test_like_escape() -> None:
    assert like_escape("50%_a\\b") == "50\\%\\_a\\\\b"
