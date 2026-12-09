"""The Conference remittance statement as Excel, in Kiswahili (BR-RPT-07)."""

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app.core.exports import day_month_year, workbook_bytes
from app.modules.banking.schemas import RemittanceStatement
from app.modules.receipts.models import RecordStatus

MONEY_FORMAT = "#,##0.00"
BOLD = Font(bold=True)
SHADE = PatternFill("solid", fgColor="E2E8F0")
MONTHS_SW = (
    "",
    "Januari",
    "Februari",
    "Machi",
    "Aprili",
    "Mei",
    "Juni",
    "Julai",
    "Agosti",
    "Septemba",
    "Oktoba",
    "Novemba",
    "Desemba",
)


def _heading(sheet: Worksheet, *titles: str) -> None:
    sheet.append(list(titles))
    for cell in sheet[sheet.max_row]:
        cell.font, cell.fill = BOLD, SHADE


def _money(sheet: Worksheet, *columns: int) -> None:
    for column in columns:
        sheet.cell(sheet.max_row, column).number_format = MONEY_FORMAT


def remittance_xlsx(report: RemittanceStatement) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    if sheet is None:  # a new workbook always has one sheet
        raise RuntimeError("openpyxl created a workbook without a sheet")
    sheet.title = "Fedha za Konferensi"
    sheet.append([f"TAARIFA YA FEDHA ZA KONFERENSI {report.year}"])
    sheet["A1"].font = Font(bold=True, size=13)
    sheet.append(["Deni la miaka iliyopita", "", "", report.earlier_outstanding])
    _money(sheet, 4)
    sheet.append([])

    _heading(sheet, "Mwezi", "Zinazodaiwa", "Zilizopelekwa", "Zilizobaki")
    for m in report.months:
        sheet.append([MONTHS_SW[m.month], m.owed, m.remitted, m.outstanding])
        _money(sheet, 2, 3, 4)
    sheet.append(["JUMLA", report.owed, report.remitted, report.outstanding])
    for cell in sheet[sheet.max_row]:
        cell.font = BOLD
    _money(sheet, 2, 3, 4)
    sheet.append([])

    _heading(sheet, "Mfuko", "Zinazodaiwa", "Zilizopelekwa", "Zilizobaki")
    for f in report.funds:
        sheet.append([f.name_sw, f.owed, f.remitted, f.outstanding])
        _money(sheet, 2, 3, 4)
    sheet.append([])

    _heading(sheet, "Tarehe", "Mwezi", "Kumbukumbu", "Kiasi", "Hali")
    for r in report.remittances:
        sheet.append(
            [
                day_month_year(r.remittance_date),
                MONTHS_SW[r.period_month],
                r.reference or "",
                r.total_amount,
                "Imebatilishwa" if r.status == RecordStatus.VOID else "",
            ]
        )
        _money(sheet, 4)

    for column, width in enumerate((26, 18, 18, 18, 16), start=1):
        sheet.column_dimensions[get_column_letter(column)].width = width
    return workbook_bytes(workbook)
