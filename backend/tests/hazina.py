"""Builds small workbooks laid out like the treasury's Hazina sheets, with made-up givers.

The real workbooks hold real giving (PDPA 2022) and stay out of the repository; this
copies their layout: per week a "WIKI INAYOISHIA TAREHE" row with the date in D, the
section titles, the header row, one row per giver with the workbook's own formulas,
two empty template rows with pre-filled receipt numbers, and a totals row of SUMs.
"""

from dataclasses import dataclass, field
from decimal import Decimal
from io import BytesIO
from typing import Any

from openpyxl import Workbook
from openpyxl.utils import get_column_letter

HEADERS = [
    "S/NO", "JINA", "REC. NO.", "JUMLA KUU", None, "ZAKA", None, "SADAKA YA PAMOJA", None,
    "ZAKA", "SADAKA 58%", "MAKAMBI", "SADAKA ZINGINE", "JUMLA", None, "SADAKA 42%",
    "MAJENGO", "WAHITAJI", "KWAYA", "AMO/DORKAS", "VIJANA", "WANAWAKE", "UINJILISTI",
    "ATAPE/UCHAPISHAJI", "SHULE YA SABATO", "SADAKA ZINGINE", "JUMLA NDOGO",
]  # fmt: skip
CONFERENCE = {"ZAKA": 6, "SADAKA_PAMOJA": 8, "MAKAMBI": 12, "C_SADAKA_ZINGINE": 13}
LOCAL_START = 16  # P (SADAKA 42%); local headers follow from Q
LOCAL = {
    "MAJENGO": "MAJENGO",
    "WAHITAJI": "WAHITAJI",
    "KWAYA": "KWAYA",
    "AMO/DORKAS": "AMO_DORKAS",
    "MNACHO": "MNACHO",
    "VIJANA": "VIJANA",
    "WANAWAKE": "WANAWAKE",
    "UINJILISTI": "UINJILISTI",
    "ATAPE/UCHAPISHAJI": "ATAPE",
    "SHULE YA SABATO": "SHULE_SABATO",
    "SADAKA ZINGINE": "L_SADAKA_ZINGINE",
}


@dataclass
class Giver:
    name: str | None
    receipt_no: Any
    amounts: dict[str, Any]  # category code → what is typed in the cell


@dataclass
class WeekBlock:
    week_date: Any  # a date, or text as the treasurer typed it
    givers: list[Giver]
    mnacho: bool = False  # column T is MNACHO instead of AMO/DORKAS (P7)
    swapped: bool = False  # R and Z swap WAHITAJI and SADAKA ZINGINE (P7)
    typed_totals: dict[str, Any] = field(default_factory=dict)  # totals typed over SUMs (P4)


def _headers(week: WeekBlock) -> list[str | None]:
    headers = list(HEADERS)
    if week.mnacho:
        headers[19] = "MNACHO"
    if week.swapped:
        headers[17], headers[25] = "SADAKA ZINGINE", "WAHITAJI"
    return headers


def _columns(headers: list[str | None]) -> dict[str, int]:
    """Category code → 1-based column for this block's headers."""
    columns = dict(CONFERENCE)
    for index, text in enumerate(headers[LOCAL_START:26], start=LOCAL_START + 1):
        if text in LOCAL:
            columns[LOCAL[text]] = index
    return columns


def hazina(*sheets: tuple[str, list[WeekBlock]]) -> bytes:
    book = Workbook()
    book.remove(book.active)  # type: ignore[arg-type]
    for title, weeks in sheets:
        sheet = book.create_sheet(title)
        top = 2
        for week in weeks:
            sheet.cell(top, 2, "WIKI INAYOISHIA TAREHE")
            sheet.cell(top, 4, week.week_date)
            sheet.cell(top + 2, 12, "MAPATO YA KONFERENSI")
            sheet.cell(top + 2, 19, "MAPATO YA KANISA")
            headers = _headers(week)
            for column, text in enumerate(headers, start=1):
                if text:
                    sheet.cell(top + 4, column, text)
            columns = _columns(headers)
            first = top + 5
            line = first
            for n, giver in enumerate(week.givers, start=1):
                sheet.cell(line, 1, n)
                sheet.cell(line, 2, giver.name)
                sheet.cell(line, 3, giver.receipt_no)
                sheet.cell(line, 4, f"=N{line}+AA{line}")
                sheet.cell(line, 10, f"=F{line}")
                sheet.cell(line, 11, f"=H{line}*0.58")
                sheet.cell(line, 14, f"=SUM(J{line}:M{line})")
                sheet.cell(line, 16, f"=H{line}*0.42")
                sheet.cell(line, 27, f"=SUM(P{line}:Z{line})")
                for code, amount in giver.amounts.items():
                    sheet.cell(line, columns[code], amount)
                line += 1
            for blank in range(2):  # template rows: a receipt number, no amounts
                sheet.cell(line, 1, f"=A{line - 1}+1")
                sheet.cell(line, 3, 9_000_000 + top * 10 + blank)
                sheet.cell(line, 4, f"=N{line}+AA{line}")
                line += 1
            for column in range(4, 28):
                letter = get_column_letter(column)
                if headers[column - 1] and column not in (10, 11, 14, 16):
                    sheet.cell(line, column, f"=SUM({letter}{first}:{letter}{line - 1})")
            for code, amount in week.typed_totals.items():
                sheet.cell(line, columns[code], amount)
            top = line + 4
    out = BytesIO()
    book.save(out)
    return out.getvalue()


def amounts(**values: int | str) -> dict[str, Decimal]:
    return {code: Decimal(str(v)).quantize(Decimal("0.01")) for code, v in values.items()}
