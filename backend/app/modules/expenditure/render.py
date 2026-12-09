"""The Matumizi register as Excel, in Kiswahili like the workbook's sheet: one row per
posted voucher, then the total of each department (BR-RPT-03)."""

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from app.core.exports import day_month_year, workbook_bytes
from app.modules.expenditure.schemas import ExpenditureRegister

MONEY_FORMAT = "#,##0.00"
BOLD = Font(bold=True)
SHADE = PatternFill("solid", fgColor="E2E8F0")
HEADINGS = ("Tarehe", "Na. ya PV", "Idara", "Mlipwaji", "Maelezo", "Mfuko", "Kiasi")


def expenditure_xlsx(report: ExpenditureRegister) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    if sheet is None:  # a new workbook always has one sheet
        raise RuntimeError("openpyxl created a workbook without a sheet")
    sheet.title = "Matumizi"
    sheet.append(["MATUMIZI YA KANISA MAHALIA"])
    sheet["A1"].font = Font(bold=True, size=13)
    sheet.append(
        [f"Kuanzia {day_month_year(report.from_date)} hadi {day_month_year(report.to_date)}"]
    )
    sheet.append([])
    sheet.append(list(HEADINGS))
    for cell in sheet[sheet.max_row]:
        cell.font, cell.fill = BOLD, SHADE
    for v in report.vouchers:
        sheet.append(
            [
                day_month_year(v.pv_date),
                v.pv_no,
                v.department_name_sw,
                v.payee,
                v.description,
                v.fund_name_sw,
                v.amount,
            ]
        )
        sheet.cell(sheet.max_row, 7).number_format = MONEY_FORMAT

    sheet.append([])
    sheet.append(["JUMLA KWA IDARA"])
    sheet.cell(sheet.max_row, 1).font = BOLD
    for d in report.by_department:
        sheet.append(["", "", d.name_sw, "", "", "", d.amount])
        sheet.cell(sheet.max_row, 7).number_format = MONEY_FORMAT
    sheet.append(["", "", "JUMLA", "", "", "", report.total])
    for cell in sheet[sheet.max_row]:
        cell.font = BOLD
    sheet.cell(sheet.max_row, 7).number_format = MONEY_FORMAT

    for column, width in enumerate((12, 14, 22, 24, 40, 22, 16), start=1):
        sheet.column_dimensions[get_column_letter(column)].width = width
    return workbook_bytes(workbook)
