"""Taarifa ya Mwezi as PDF and Excel, in Kiswahili with the workbook's headings
(System Design §5, §6). Both are drawn from the same report body as the screen."""

from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties

from app.core.exports import MONTHS_SW, day_month_year, html_to_pdf, render_html, workbook_bytes
from app.modules.reports.schemas import FundSection, MonthlyConferenceReport

TITLE = "TAARIFA YA MWEZI YA FEDHA ZA AMANA NA KANISA MAHALIA"
SIGNERS = ("Mhazini", "Mzee wa Kanisa", "Mchungaji")
SECTION_NAMES = {"CONFERENCE": "FEDHA ZA AMANA", "LOCAL": "FEDHA ZA KANISA MAHALIA"}
STATUS_SW = {
    "DRAFT": "Rasimu",
    "SUBMITTED": "Imewasilishwa",
    "VERIFIED": "Imehakikiwa",
    "REJECTED": "Imerudishwa",
}


def period(report: MonthlyConferenceReport) -> str:
    return f"{MONTHS_SW[report.month - 1]} {report.year}"


def filename(report: MonthlyConferenceReport, extension: str) -> str:
    return f"taarifa-ya-mwezi-{report.year}-{report.month:02d}.{extension}"


def monthly_conference_pdf(report: MonthlyConferenceReport) -> bytes:
    html = render_html(
        "reports/monthly_conference.html",
        report=report,
        title=TITLE,
        period=period(report),
        sections=[(SECTION_NAMES[s.fund_type], s) for s in (report.conference, report.local)],
        signers=SIGNERS,
        status_sw=STATUS_SW,
    )
    return html_to_pdf(html)


# --- Excel ------------------------------------------------------------------------------

MONEY_FORMAT = "#,##0.00"
THIN = Side(style="thin", color="94A3B8")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
BOLD = Font(bold=True)
SHADE = PatternFill("solid", fgColor="E2E8F0")


def monthly_conference_xlsx(report: MonthlyConferenceReport) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    if sheet is None:  # a new workbook always has one sheet
        raise RuntimeError("openpyxl created a workbook without a sheet")
    sheet.title = "Taarifa ya Mwezi"
    last_col = len(report.weeks) + 2  # label, the weeks, JUMLA

    def heading(row: int, text: str, size: int = 11) -> None:
        sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=last_col)
        cell = sheet.cell(row, 1, text)
        cell.font = Font(bold=True, size=size)
        cell.alignment = Alignment(horizontal="center")

    heading(1, "SEVENTH-DAY ADVENTIST CHURCH", 13)
    heading(2, (report.conference_name or "").upper())
    heading(3, TITLE)
    sheet.cell(5, 1, f"Kanisa: {report.church_name}").font = BOLD
    sheet.cell(5, 3, f"Mtaa: {report.district_name or ''}").font = BOLD
    sheet.cell(6, 1, f"Mwezi: {period(report)}").font = BOLD

    row = 8
    header = [
        "MAELEZO",
        *(f"Wiki {i} ({day_month_year(w)})" for i, w in enumerate(report.weeks, start=1)),
        "JUMLA",
    ]
    for col, text in enumerate(header, start=1):
        cell = sheet.cell(row, col, text)
        cell.font, cell.fill, cell.border = BOLD, SHADE, BOX
        cell.alignment = Alignment(horizontal="center", wrap_text=True)

    def amounts(r: int, label: str, weeks: list[Decimal], total: Decimal, bold: bool) -> None:
        first = sheet.cell(r, 1, label)
        first.border = BOX
        first.font = Font(bold=bold)
        for col, value in enumerate([*weeks, total], start=2):
            cell = sheet.cell(r, col, value)
            cell.number_format, cell.border = MONEY_FORMAT, BOX
            cell.font = Font(bold=bold or col == last_col)

    def section(r: int, s: FundSection) -> int:
        sheet.merge_cells(start_row=r, start_column=1, end_row=r, end_column=last_col)
        title = sheet.cell(r, 1, SECTION_NAMES[s.fund_type])
        title.font, title.fill = BOLD, SHADE
        r += 1
        for line in s.lines:
            amounts(r, line.name_sw, line.weeks, line.total, bold=False)
            r += 1
        amounts(r, "JUMLA", s.collected, s.collected_total, bold=True)
        amounts(r + 1, "ZILIZOPELEKWA BENKI", s.banked, s.banked_total, bold=False)
        amounts(r + 2, "TOFAUTI", s.difference, s.difference_total, bold=True)
        return r + 4

    row = section(row + 1, report.conference)
    row = section(row, report.local)
    amounts(row, "JUMLA YA MAPATO (AMANA + MAHALIA)", report.income, report.income_total, True)
    row += 2

    if report.pending_batches:
        sheet.cell(row, 1, "ANGALIA: makundi haya ya mwezi huu bado hayajachapishwa (posted),")
        sheet.cell(row, 1).font = Font(bold=True, color="B91C1C")
        sheet.cell(row + 1, 1, "kwa hiyo hayamo kwenye taarifa hii:")
        row += 2
        for b in report.pending_batches:
            status = STATUS_SW.get(b.status.value, b.status.value)
            sheet.cell(row, 1, f"{day_month_year(b.week_ending_date)}  {b.description or ''}")
            sheet.cell(row, 2, status)
            row += 1
        row += 1

    row += 1
    for signer in SIGNERS:
        sheet.cell(row, 1, signer).font = BOLD
        sheet.cell(row, 2, "Jina: ______________________")
        sheet.cell(row, 4, "Sahihi: ______________")
        sheet.cell(row, last_col, "Tarehe: __________")
        row += 2

    sheet.column_dimensions["A"].width = 36
    for col in range(2, last_col + 1):
        sheet.column_dimensions[get_column_letter(col)].width = 18
    sheet.row_dimensions[8].height = 30
    sheet.freeze_panes = "B9"
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    return workbook_bytes(workbook)
