"""Suggests who a typed workbook name is (Database Design §9 step 4, P9).

Names were typed by hand, so spellings vary: names are compared by their words in any
order, with a similarity score (difflib, standard library). Only an exact match (the
same words) is chosen by itself; anything else is a suggestion the treasurer confirms,
because giving put on the wrong member would show on that member's statement.
"""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from difflib import SequenceMatcher

ANONYMOUS_NAMES = {"SHEMASI MKUU", "SHEMASI", "MASHEMASI", "SADAKA ISIYO NA JINA", "SADAKA"}
HOUSEHOLD_PREFIXES = (
    "FAMILIA YA ",
    "FAMILY YA ",
    "FAMILY OF ",
    "FAM YA ",
    "MR NA MRS ",
    "MR MRS ",
    "BW NA BI ",
    "MZEE NA MAMA ",
)
SUGGEST_FROM = 0.75
MEMBER_SUGGESTIONS = 3
HOUSEHOLD_SUGGESTIONS = 2


def normalize(name: str | None) -> str:
    """Upper case, no accents, '&' read as 'NA', punctuation as spaces."""
    if not name:
        return ""
    text = unicodedata.normalize("NFKD", name)
    text = "".join(c for c in text if not unicodedata.combining(c)).upper()
    text = text.replace("&", " NA ").replace(" AND ", " NA ")
    text = re.sub(r"[^A-Z0-9 ]+", " ", text)
    return " ".join(text.split())


def household_part(name: str) -> str | None:
    """'FAMILIA YA MUSHI' → 'MUSHI'; None when the name is not a household's."""
    for prefix in HOUSEHOLD_PREFIXES:
        if name.startswith(prefix):
            return name.removeprefix(prefix).strip() or None
    return None


def _words(text: str) -> str:
    return " ".join(sorted(text.split()))


def similarity(a: str, b: str) -> float:
    """1.0 for the same words in any order; otherwise difflib's ratio of the sorted words."""
    left, right = _words(a), _words(b)
    if not left or not right:
        return 0.0
    if left == right:
        return 1.0
    matcher = SequenceMatcher(None, left, right)
    if matcher.real_quick_ratio() < SUGGEST_FROM or matcher.quick_ratio() < SUGGEST_FROM:
        return 0.0
    return round(matcher.ratio(), 3)


@dataclass(frozen=True)
class Person:
    id: int
    names: tuple[str, ...]  # normalized: full name, and first + last name
    label: str
    detail: str | None


@dataclass(frozen=True)
class Household:
    id: int
    name: str  # normalized, without a "FAMILIA YA" prefix
    label: str
    detail: str | None


@dataclass(frozen=True)
class Candidate:
    giver_type: str  # MEMBER or HOUSEHOLD
    id: int
    name: str
    detail: str | None
    score: float


@dataclass(frozen=True)
class Match:
    giver_type: str  # the default choice: MEMBER, HOUSEHOLD, VISITOR or ANONYMOUS
    member_id: int | None
    household_id: int | None
    candidates: list[Candidate]


def person(member_id: int, first: str, middle: str | None, last: str, detail: str | None) -> Person:
    full = " ".join(p for p in (first, middle, last) if p)
    names = {normalize(full), normalize(f"{first} {last}")}
    return Person(member_id, tuple(sorted(names)), full, detail)


def household(household_id: int, name: str, detail: str | None) -> Household:
    clean = normalize(name)
    return Household(household_id, household_part(clean) or clean, name, detail)


def match(name: str | None, people: Iterable[Person], households: Iterable[Household]) -> Match:
    clean = normalize(name)
    if not clean or clean in ANONYMOUS_NAMES:
        return Match("ANONYMOUS", None, None, [])
    family = household_part(clean)
    found_households = sorted(
        (
            Candidate("HOUSEHOLD", h.id, h.label, h.detail, score)
            for h in households
            if (score := similarity(family or clean, h.name)) >= SUGGEST_FROM
        ),
        key=lambda c: (-c.score, c.name),
    )[:HOUSEHOLD_SUGGESTIONS]
    found_people = sorted(
        (
            Candidate("MEMBER", p.id, p.label, p.detail, score)
            for p in people
            if (score := max(similarity(clean, n) for n in p.names)) >= SUGGEST_FROM
        ),
        key=lambda c: (-c.score, c.name),
    )[:MEMBER_SUGGESTIONS]
    candidates = found_households + found_people if family else found_people + found_households

    def only_exact(found: list[Candidate]) -> Candidate | None:
        exact = [c for c in found if c.score == 1.0]
        return exact[0] if len(exact) == 1 else None

    if family and (chosen := only_exact(found_households)):
        return Match("HOUSEHOLD", None, chosen.id, candidates)
    if not family and (chosen := only_exact(found_people)):
        return Match("MEMBER", chosen.id, None, candidates)
    return Match("VISITOR", None, None, candidates)
