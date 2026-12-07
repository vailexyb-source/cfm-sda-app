"""Small input-cleaning helpers shared by the API schemas and services."""

import re

_SPACES = re.compile(r"\s+")
_PHONE_JUNK = re.compile(r"[\s\-().]")
_PHONE = re.compile(r"\+?[0-9]{7,15}")


def clean(value: str | None) -> str | None:
    """Trims and collapses inner whitespace; an empty string becomes None."""
    if value is None:
        return None
    value = _SPACES.sub(" ", value).strip()
    return value or None


def clean_required(value: str) -> str:
    """`clean` for a required field: blank input is an error, not None."""
    cleaned = clean(value)
    if cleaned is None:
        raise ValueError("must not be blank")
    return cleaned


def normalize_phone(value: str | None) -> str | None:
    """Stores Tanzanian numbers one way, so duplicates can be found:
    "0712 345 678", "712345678" and "+255 712 345 678" all become "+255712345678".
    Other international numbers keep their "+"; anything else is refused."""
    value = clean(value)
    if value is None:
        return None
    digits = _PHONE_JUNK.sub("", value)
    if digits.startswith("00"):
        digits = "+" + digits[2:]
    if not _PHONE.fullmatch(digits):
        raise ValueError("not a phone number")
    if digits.startswith("+"):
        return digits
    if digits.startswith("255") and len(digits) == 12:
        return "+" + digits
    if digits.startswith("0") and len(digits) == 10:
        return "+255" + digits[1:]
    if len(digits) == 9 and digits[0] in "67":  # mobile number without the leading 0
        return "+255" + digits
    return digits


def like_escape(term: str) -> str:
    """Escapes LIKE wildcards in user input (MariaDB's default escape character is the
    backslash)."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
