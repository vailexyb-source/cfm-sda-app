"""Reading Hazina workbooks and matching typed names (step 29, Database Design §9)."""

import zipfile
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO

import pytest

from app.modules.imports import matching
from app.modules.imports.workbook import (
    WorkbookError,
    clean_header,
    parse_week_date,
    read_workbook,
)
from tests.hazina import Giver, WeekBlock, amounts, hazina

# --- Week dates (P8) ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (datetime(2023, 12, 16), date(2023, 12, 16)),
        (date(2023, 12, 16), date(2023, 12, 16)),
        ("16/12/2023", date(2023, 12, 16)),
        ("16/`12/2023", date(2023, 12, 16)),  # the typo found in the workbook
        ("16-12-23", date(2023, 12, 16)),
        (" 6.1.2024 ", date(2024, 1, 6)),
        ("31/02/2024", None),
        ("wiki ya kwanza", None),
        (None, None),
        (45000, None),
    ],
)
def test_week_dates_are_read_from_dates_and_text(value: object, expected: date | None) -> None:
    assert parse_week_date(value) == expected


def test_headers_are_compared_without_spacing_or_case() -> None:
    assert clean_header("  amo / dorkas ") == "AMO/DORKAS"
    assert clean_header(None) == ""


# --- Workbooks -------------------------------------------------------------------------


def test_weeks_rows_and_columns_are_read_by_header() -> None:
    data = hazina(
        (
            "JANUARY",
            [
                WeekBlock(
                    "16/`12/2023",
                    [
                        Giver("SHEMASI MKUU", 1341121, {"SADAKA_PAMOJA": 12800}),
                        Giver("Asha Majaribio", 1341122, {"ZAKA": 2500, "MAJENGO": 2500}),
                        Giver("FAMILIA YA MFANO", "1341123", {"MAKAMBI": 1000, "VIJANA": "500"}),
                    ],
                ),
                WeekBlock("23/12/2023", []),  # an empty template week
                WeekBlock(
                    date(2023, 12, 30),
                    [
                        Giver(
                            "Juma Jaribu",
                            1341130,
                            {"MNACHO": 700, "WAHITAJI": 300, "L_SADAKA_ZINGINE": 200},
                        )
                    ],
                    mnacho=True,
                    swapped=True,
                ),
            ],
        ),
        ("FEBRUARY", [WeekBlock("16/7/2016", [])]),
    )
    book = read_workbook(data)
    assert book.empty_weeks == 2
    first, third = book.weeks
    assert (first.sheet, first.row, first.week_date) == ("JANUARY", 2, date(2023, 12, 16))
    assert first.date_text == "16/`12/2023"
    assert first.columns["F"] == "ZAKA" and "J" not in first.columns  # J is the Zaka copy
    assert first.columns["M"] == "C_SADAKA_ZINGINE" and first.columns["Z"] == "L_SADAKA_ZINGINE"
    assert [(r.name, r.receipt_no, r.amounts) for r in first.rows] == [
        ("SHEMASI MKUU", "1341121", amounts(SADAKA_PAMOJA=12800)),
        ("Asha Majaribio", "1341122", amounts(ZAKA=2500, MAJENGO=2500)),
        ("FAMILIA YA MFANO", "1341123", amounts(MAKAMBI=1000, VIJANA=500)),
    ]
    assert first.rows[0].row == 7
    # P7: T holds MNACHO in this block, and R and Z have swapped meanings.
    assert third.columns["T"] == "MNACHO"
    assert third.columns["R"] == "L_SADAKA_ZINGINE" and third.columns["Z"] == "WAHITAJI"
    assert third.rows[0].amounts == amounts(MNACHO=700, WAHITAJI=300, L_SADAKA_ZINGINE=200)


def test_typed_totals_are_kept_for_comparison_and_odd_cells_are_noted() -> None:
    data = hazina(
        (
            "MARCH",
            [
                WeekBlock(
                    date(2024, 3, 2),
                    [
                        Giver("Asha Majaribio", 1, {"ZAKA": 1000, "KWAYA": "elfu moja"}),
                        Giver("Juma Jaribu", 2, {"ZAKA": "2,000", "MAJENGO": -50}),
                        Giver(None, None, {"SADAKA_PAMOJA": 300.555}),
                    ],
                    typed_totals={"ZAKA": 124750},  # P4: a total typed over its formula
                )
            ],
        )
    )
    [week] = read_workbook(data).weeks
    assert week.workbook_totals == {"ZAKA": Decimal("124750.00")}  # SUMs were never calculated
    rows = week.rows
    assert rows[0].amounts == amounts(ZAKA=1000)
    assert rows[0].notes == ["S: not an amount: elfu moja"]
    assert rows[1].amounts == amounts(ZAKA=2000)
    assert rows[1].notes == ["Q: negative amount -50 left out"]
    assert (rows[2].name, rows[2].receipt_no, rows[2].amounts) == (
        None,
        None,
        amounts(SADAKA_PAMOJA="300.56"),
    )


def test_unknown_headers_are_noted() -> None:
    data = hazina(("APRIL", [WeekBlock(date(2024, 4, 6), [Giver("A B", 1, {"ZAKA": 10})])]))
    book = read_workbook(data)
    assert book.weeks[0].notes == []
    # Rename a local header to something the app does not know.
    from openpyxl import load_workbook

    loaded = load_workbook(BytesIO(data))
    loaded["APRIL"]["S6"] = "HARAMBEE"
    out = BytesIO()
    loaded.save(out)
    [week] = read_workbook(out.getvalue()).weeks
    assert week.notes == ["column S \u201cHARAMBEE\u201d is not known"]
    assert "S" not in week.columns


def test_files_that_are_not_workbooks_are_refused() -> None:
    with pytest.raises(WorkbookError) as err:
        read_workbook(b"%PDF-1.7 not a workbook")
    assert err.value.code == "IMPORT_NOT_XLSX"
    zipped = BytesIO()
    with zipfile.ZipFile(zipped, "w") as archive:
        archive.writestr("hello.txt", "hi")
    with pytest.raises(WorkbookError) as err:
        read_workbook(zipped.getvalue())
    assert err.value.code == "IMPORT_NOT_XLSX"
    with pytest.raises(WorkbookError) as err:
        read_workbook(b"PK\x03\x04" + b"\0" * (21 * 1024 * 1024))
    assert err.value.code == "IMPORT_FILE_TOO_LARGE"


def test_a_workbook_without_week_blocks_is_refused() -> None:
    from openpyxl import Workbook

    out = BytesIO()
    Workbook().save(out)
    with pytest.raises(WorkbookError) as err:
        read_workbook(out.getvalue())
    assert err.value.code == "IMPORT_NO_WEEKS"


# --- Matching names (P9) -------------------------------------------------------------------


def test_names_are_normalized() -> None:
    assert matching.normalize(" Mr. & Mrs  Mwita ") == "MR NA MRS MWITA"
    assert matching.normalize("Zuhura Sémé") == "ZUHURA SEME"
    assert matching.household_part("FAMILIA YA MWITA") == "MWITA"
    assert matching.household_part("MWITA JUMA") is None


def test_similarity_ignores_word_order() -> None:
    assert matching.similarity("JUMA MWITA", "MWITA JUMA") == 1.0
    assert 0.8 < matching.similarity("JUMA MWITTA", "JUMA MWITA") < 1.0
    assert matching.similarity("JUMA", "") == 0.0
    assert matching.similarity("ASHA", "PETRO KIMARO") == 0.0


PEOPLE = [
    matching.person(1, "Juma", "Petro", "Mwita", "M-0001"),
    matching.person(2, "Asha", None, "Mwita", "M-0002"),
    matching.person(3, "Juma", None, "Mwitta", "M-0003"),
]
HOMES = [matching.household(7, "Familia ya Mwita", "Mikongeni")]


def test_only_an_exact_match_is_chosen_by_itself() -> None:
    exact = matching.match("MWITA JUMA PETRO", PEOPLE, HOMES)
    assert (exact.giver_type, exact.member_id) == ("MEMBER", 1)
    by_first_and_last = matching.match("Asha Mwita", PEOPLE, HOMES)
    assert (by_first_and_last.giver_type, by_first_and_last.member_id) == ("MEMBER", 2)
    # "JUMA MWITA" is the first and last name of member 1, and close to member 3: suggest.
    close = matching.match("JUMA MWITA", PEOPLE, HOMES)
    assert close.giver_type == "MEMBER" and close.member_id == 1
    typo = matching.match("JUMA MWITAA", PEOPLE, HOMES)
    assert typo.giver_type == "VISITOR" and typo.member_id is None
    assert [c.id for c in typo.candidates if c.giver_type == "MEMBER"][:2] in ([1, 3], [3, 1])


def test_households_and_loose_offerings() -> None:
    family = matching.match("FAMILIA YA MWITA", PEOPLE, HOMES)
    assert (family.giver_type, family.household_id) == ("HOUSEHOLD", 7)
    assert family.candidates[0].giver_type == "HOUSEHOLD"
    couple = matching.match("MR & MRS MWITA", PEOPLE, HOMES)
    assert (couple.giver_type, couple.household_id) == ("HOUSEHOLD", 7)
    for name in ("SHEMASI MKUU", "shemasi", None, ""):
        assert matching.match(name, PEOPLE, HOMES).giver_type == "ANONYMOUS"
    stranger = matching.match("Petronila Kimaro", PEOPLE, HOMES)
    assert (stranger.giver_type, stranger.candidates) == ("VISITOR", [])
