"""Reads the treasury's *Hazina* workbooks (BRS §2.1, Database Design §9).

Each month sheet holds up to five week blocks. A block starts at a "WIKI INAYOISHIA
TAREHE" row with the week date beside it, has a header row (S/NO, JINA, REC. NO. …), one
row per giver and a totals row of SUM formulas. Only what the treasurer typed is read:
the name (B), the receipt number (C) and the input amount columns. The workbook's own
formulas (Zaka copy, the 58/42 split, row and block totals) are ignored, because the app
recalculates them; the totals row is kept only to compare against (P1 to P4).

Columns are found by their header text in each block, not by letter, because they move
(P7): column T is AMO/DORKAS in some weeks and MNACHO in others, and R and Z swap
between WAHITAJI and SADAKA ZINGINE. "SADAKA ZINGINE" before the Conference JUMLA
column is the Conference's; after it, the local one.

Pure code: no database. The workbook is untrusted input (size, zip and XML are checked
before openpyxl reads it; openpyxl parses XML with defusedxml).
"""

import re
import unicodedata
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from io import BytesIO
from typing import Any

import openpyxl
from openpyxl.utils import get_column_letter

MAX_FILE_BYTES = 20 * 1024 * 1024  # Security §6.3: 20 MB for imports
MAX_UNPACKED_BYTES = 200 * 1024 * 1024  # a zip bomb stops here
MAX_ROWS_PER_SHEET = 20_000
MAX_SHEETS = 60
CENT = Decimal("0.01")

WEEK_MARK = "WIKI INAYOISHIA"
# Header text → income category code. "SADAKA ZINGINE" is placed by the JUMLA column.
CONFERENCE_HEADERS = {
    "ZAKA": "ZAKA",
    "SADAKA YA PAMOJA": "SADAKA_PAMOJA",
    "MAKAMBI": "MAKAMBI",
    "SADAKA ZINGINE": "C_SADAKA_ZINGINE",
}
LOCAL_HEADERS = {
    "MAJENGO": "MAJENGO",
    "WAHITAJI": "WAHITAJI",
    "KWAYA": "KWAYA",
    "AMO/DORKAS": "AMO_DORKAS",
    "AMO/DORCAS": "AMO_DORKAS",
    "MNACHO": "MNACHO",
    "VIJANA": "VIJANA",
    "WANAWAKE": "WANAWAKE",
    "UINJILISTI": "UINJILISTI",
    "ATAPE": "ATAPE",
    "ATAPE/UCHAPISHAJI": "ATAPE",
    "SHULE YA SABATO": "SHULE_SABATO",
    "SADAKA ZINGINE": "L_SADAKA_ZINGINE",
}
# Columns the workbook calculates: never read.
COMPUTED = {"JUMLA KUU", "SADAKA 58%", "SADAKA 42%", "S/NO", "JINA", "REC. NO.", "REC NO"}
CONFERENCE_END = "JUMLA"
LOCAL_END = "JUMLA NDOGO"


class WorkbookError(Exception):
    """The file cannot be read as a Hazina workbook."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass
class Row:
    row: int  # the sheet row number, as Excel shows it
    name: str | None
    receipt_no: str | None
    amounts: dict[str, Decimal]  # category code → amount
    notes: list[str] = field(default_factory=list)


@dataclass
class Week:
    sheet: str
    row: int  # the "WIKI INAYOISHIA TAREHE" row
    date_text: str | None  # as written in the workbook
    week_date: date | None  # read from it, when it can be
    columns: dict[str, str]  # column letter → category code
    rows: list[Row]
    workbook_totals: dict[str, Decimal]  # category code → the totals row's figure
    notes: list[str] = field(default_factory=list)


@dataclass
class Workbook:
    weeks: list[Week]  # only weeks with at least one amount
    empty_weeks: int  # template blocks with nothing typed in them


def clean_header(value: Any) -> str:
    text = " ".join(str(value).upper().split()) if value is not None else ""
    return text.replace(" /", "/").replace("/ ", "/")


def parse_week_date(value: Any) -> date | None:
    """A real date, or text such as 16/12/2023, 16-12-23 or the typo 16/`12/2023."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        return None
    parts = re.findall(r"\d+", value)
    if len(parts) != 3:
        return None
    day, month, year = (int(p) for p in parts)
    if year < 100:
        year += 2000
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _amount(value: Any) -> tuple[Decimal | None, str | None]:
    """An amount from a cell: (amount, None), (None, None) for empty, or (None, problem)."""
    if value is None or value == "":
        return None, None
    if isinstance(value, bool):
        return None, f"not an amount: {value}"
    if isinstance(value, int | float | Decimal):
        number = Decimal(str(value))
    else:
        text = str(value).strip().replace(",", "").removesuffix("/=").strip()
        if not text or text == "-":
            return None, None
        try:
            number = Decimal(text)
        except InvalidOperation:
            return None, f"not an amount: {str(value)[:30]}"
    if not number.is_finite():
        return None, "not an amount"
    if number < 0:
        return None, f"negative amount {number} left out"
    if number == 0:
        return None, None
    return number.quantize(CENT, rounding=ROUND_HALF_UP), None


def _receipt_no(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = str(value).strip()
    return text[:30] or None


def _name(value: Any) -> str | None:
    if value is None:
        return None
    text = " ".join(unicodedata.normalize("NFC", str(value)).split())
    return text[:150] or None


def _map_columns(header: tuple[Any, ...]) -> tuple[dict[int, str], int | None, list[str]]:
    """Input columns (0-based index → category code), the JUMLA NDOGO index, and notes."""
    columns: dict[int, str] = {}
    notes: list[str] = []
    section = "CONFERENCE"
    seen: set[str] = set()
    end: int | None = None
    for index, raw in enumerate(header):
        if index < 3:  # S/NO, JINA, REC. NO.
            continue
        text = clean_header(raw)
        if not text or text in COMPUTED:
            continue
        if text == LOCAL_END:
            end = index
            break
        if section == "CONFERENCE" and text == CONFERENCE_END:
            section = "LOCAL"
            continue
        headers = CONFERENCE_HEADERS if section == "CONFERENCE" else LOCAL_HEADERS
        code = headers.get(text)
        if code is None:
            notes.append(f"column {get_column_letter(index + 1)} \u201c{text}\u201d is not known")
            continue
        if code in seen:  # the Zaka copy (J = F) after Sadaka ya Pamoja
            continue
        seen.add(code)
        columns[index] = code
    return columns, end, notes


def _check_zip(data: bytes) -> None:
    if len(data) > MAX_FILE_BYTES:
        raise WorkbookError("IMPORT_FILE_TOO_LARGE", "The file is larger than 20 MB")
    if not data.startswith(b"PK\x03\x04"):
        raise WorkbookError("IMPORT_NOT_XLSX", "This is not an Excel workbook (.xlsx)")
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            unpacked = sum(info.file_size for info in archive.infolist())
            names = set(archive.namelist())
    except zipfile.BadZipFile as exc:
        raise WorkbookError("IMPORT_NOT_XLSX", "This is not an Excel workbook (.xlsx)") from exc
    if unpacked > MAX_UNPACKED_BYTES:
        raise WorkbookError("IMPORT_FILE_TOO_LARGE", "The workbook is too large to read")
    if "xl/workbook.xml" not in names:
        raise WorkbookError("IMPORT_NOT_XLSX", "This is not an Excel workbook (.xlsx)")


def _load(data: bytes, *, values: bool) -> Any:
    try:
        return openpyxl.load_workbook(BytesIO(data), read_only=True, data_only=values)
    except Exception as exc:  # openpyxl raises many kinds for a broken file
        raise WorkbookError("IMPORT_NOT_XLSX", "The workbook cannot be read") from exc


def _sheet_rows(sheet: Any) -> list[tuple[Any, ...]]:
    rows: list[tuple[Any, ...]] = []
    for row in sheet.iter_rows(values_only=True):
        rows.append(tuple(row))
        if len(rows) > MAX_ROWS_PER_SHEET:
            raise WorkbookError("IMPORT_FILE_TOO_LARGE", f"Sheet {sheet.title} has too many rows")
    return rows


def _cell(rows: list[tuple[Any, ...]], index: int, column: int) -> Any:
    row = rows[index] if index < len(rows) else ()
    return row[column] if column < len(row) else None


def _is_total(formulas: list[tuple[Any, ...]], index: int) -> bool:
    """The block's totals row: SUM formulas where the givers' rows have their own."""
    for column in (3, 5, 7):  # D (Jumla Kuu), F (Zaka), H (Sadaka ya Pamoja)
        value = _cell(formulas, index, column)
        if isinstance(value, str) and value.replace(" ", "").upper().startswith("=SUM("):
            return True
    return False


def _read_sheet(
    title: str, formulas: list[tuple[Any, ...]], values: list[tuple[Any, ...]]
) -> tuple[list[Week], int]:
    starts = [
        i for i, row in enumerate(formulas) if len(row) > 1 and WEEK_MARK in clean_header(row[1])
    ]
    weeks: list[Week] = []
    empty = 0
    for n, start in enumerate(starts):
        stop = starts[n + 1] if n + 1 < len(starts) else len(formulas)
        header_at = next(
            (
                i
                for i in range(start + 1, min(stop, start + 10))
                if clean_header(_cell(formulas, i, 1)) == "JINA"
            ),
            None,
        )
        if header_at is None:
            continue
        columns, end, notes = _map_columns(formulas[header_at])
        date_cell = next(
            (v for v in formulas[start][2:8] if v is not None and str(v).strip()), None
        )
        week_date = parse_week_date(date_cell)
        date_text = (
            date_cell.date().isoformat()
            if isinstance(date_cell, datetime)
            else (str(date_cell).strip()[:40] if date_cell is not None else None)
        )
        rows: list[Row] = []
        totals: dict[str, Decimal] = {}
        for i in range(header_at + 1, stop):
            if _is_total(formulas, i):
                for column, code in columns.items():
                    amount, _ = _amount(_cell(values, i, column))
                    if amount is not None:
                        totals[code] = amount
                break
            amounts: dict[str, Decimal] = {}
            row_notes: list[str] = []
            for column, code in columns.items():
                amount, problem = _amount(_cell(values, i, column))
                if problem:
                    row_notes.append(f"{get_column_letter(column + 1)}: {problem}")
                if amount is not None:
                    amounts[code] = amount
            if not amounts and not row_notes:
                continue  # an empty template row (it may carry a pre-filled receipt number)
            rows.append(
                Row(
                    row=i + 1,
                    name=_name(_cell(values, i, 1)),
                    receipt_no=_receipt_no(_cell(values, i, 2)),
                    amounts=amounts,
                    notes=row_notes,
                )
            )
        if not any(r.amounts for r in rows):
            empty += 1
            continue
        if end is None:
            notes.append("no JUMLA NDOGO column: local columns may be incomplete")
        weeks.append(
            Week(
                sheet=title,
                row=start + 1,
                date_text=date_text,
                week_date=week_date,
                columns={get_column_letter(c + 1): code for c, code in columns.items()},
                rows=rows,
                workbook_totals=totals,
                notes=notes,
            )
        )
    return weeks, empty


def read_workbook(data: bytes) -> Workbook:
    """Every week block with amounts in it, sheet by sheet in workbook order."""
    _check_zip(data)
    with_formulas = _load(data, values=False)
    with_values = _load(data, values=True)
    try:
        if len(with_formulas.worksheets) > MAX_SHEETS:
            raise WorkbookError("IMPORT_FILE_TOO_LARGE", "The workbook has too many sheets")
        weeks: list[Week] = []
        empty = 0
        for sheet in with_formulas.worksheets:
            formulas = _sheet_rows(sheet)
            values = _sheet_rows(with_values[sheet.title])
            found, blank = _read_sheet(sheet.title, formulas, values)
            weeks.extend(found)
            empty += blank
    finally:
        with_formulas.close()
        with_values.close()
    if not weeks and not empty:
        raise WorkbookError(
            "IMPORT_NO_WEEKS", "No week blocks (\u201cWIKI INAYOISHIA TAREHE\u201d) were found"
        )
    return Workbook(weeks=weeks, empty_weeks=empty)
