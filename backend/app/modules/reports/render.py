"""Taarifa ya Mwezi as PDF and Excel, in Kiswahili with the workbook's headings
(System Design §5, §6). Both are drawn from the same report body as the screen."""

from datetime import date
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties

from app.core.exports import (
    MONTHS_SW,
    day_month_year,
    html_to_pdf,
    money,
    render_html,
    workbook_bytes,
)
from app.modules.reports.schemas import (
    BudgetSection,
    Cell,
    ColumnKind,
    FundSection,
    IncomeExpenditureReport,
    ListReport,
    MonthlyConferenceReport,
)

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


# --- Income & Expenditure vs Budget (BR-RPT-04) ----------------------------------------

YTD_TITLE = "TAARIFA YA MAPATO NA MATUMIZI YA MWEZI (HADI SASA) DHIDI YA BAJETI"
YTD_SECTIONS = (
    ("conference", "MAPATO YA KONFERENSI (AMANA)"),
    ("local", "MAPATO YA KANISA MAHALIA"),
    ("expense", "MATUMIZI KWA IDARA"),
)
YTD_HEADINGS = ("MAELEZO", "HALISI", "BAJETI YA MWAKA", "BAJETI HADI SASA", "TOFAUTI")


def ytd_period(report: IncomeExpenditureReport) -> str:
    return f"{MONTHS_SW[report.month - 1]} {report.year}"


def ytd_filename(report: IncomeExpenditureReport, extension: str) -> str:
    return f"mapato-na-matumizi-{report.year}-{report.month:02d}.{extension}"


def _budget_note(report: IncomeExpenditureReport) -> str:
    if report.budget is None:
        return "Hakuna bajeti iliyoidhinishwa kwa mwaka huu."
    minute = f", kumb. {report.budget.board_minute_ref}" if report.budget.board_minute_ref else ""
    return f"Bajeti ya {report.fiscal_year}, marekebisho {report.budget.revision_no}{minute}"


def income_expenditure_pdf(report: IncomeExpenditureReport) -> bytes:
    html = render_html(
        "reports/income_expenditure.html",
        report=report,
        title=YTD_TITLE,
        period=ytd_period(report),
        sections=[(name, getattr(report, key)) for key, name in YTD_SECTIONS],
        headings=YTD_HEADINGS,
        budget_note=_budget_note(report),
    )
    return html_to_pdf(html)


def income_expenditure_xlsx(report: IncomeExpenditureReport) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    if sheet is None:  # a new workbook always has one sheet
        raise RuntimeError("openpyxl created a workbook without a sheet")
    sheet.title = "Mapato na Matumizi"
    sheet.append([YTD_TITLE])
    sheet["A1"].font = Font(bold=True, size=12)
    sheet.append([f"Kanisa: {report.church_name}"])
    sheet.append(
        [
            f"Hadi mwisho wa {ytd_period(report)} (mwezi {report.months_elapsed} wa mwaka wa"
            f" fedha {report.fiscal_year}, kuanzia {day_month_year(report.fiscal_start)})"
        ]
    )
    sheet.append([_budget_note(report)])
    sheet.append([])

    def money_row(values: list[object], bold: bool = False) -> None:
        sheet.append(values)
        for col in range(1, len(values) + 1):
            cell = sheet.cell(sheet.max_row, col)
            cell.border = BOX
            cell.font = Font(bold=bold)
            if col > 1:
                cell.number_format = MONEY_FORMAT

    for key, name in YTD_SECTIONS:
        section: BudgetSection = getattr(report, key)
        sheet.append([name])
        sheet.cell(sheet.max_row, 1).font = BOLD
        sheet.cell(sheet.max_row, 1).fill = SHADE
        sheet.append(list(YTD_HEADINGS))
        for cell in sheet[sheet.max_row]:
            cell.font, cell.fill, cell.border = BOLD, SHADE, BOX
        for x in section.lines:
            money_row([x.name_sw, x.actual, x.budget_annual, x.budget_ytd, x.variance])
        money_row(
            [
                "JUMLA",
                section.actual,
                section.budget_annual,
                section.budget_ytd,
                section.variance,
            ],
            bold=True,
        )
        sheet.append([])

    money_row(["SALIO (mapato ya mahalia - matumizi)", report.balance], bold=True)
    bank = "Haijaandikwa" if report.bank_balance is None else report.bank_balance
    money_row(["SALIO HALISI BENKI", bank], bold=True)
    if report.reconciliation_difference is not None:
        money_row(["TOFAUTI (benki - salio)", report.reconciliation_difference], bold=True)
    if report.bank_as_of:
        sheet.append([f"Salio la benki hadi {day_month_year(report.bank_as_of)}"])

    sheet.column_dimensions["A"].width = 42
    for col in "BCDE":
        sheet.column_dimensions[col].width = 18
    sheet.page_setup.orientation = "portrait"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    return workbook_bytes(workbook)


# --- List reports: leadership, membership, assets (BR-RPT-09..11) ---------------------


def _shown(value: Cell, kind: ColumnKind) -> str:
    """A cell as printed: money with thousands, dates as dd/mm/yyyy, blanks empty."""
    if value is None:
        return ""
    if kind == "money" and isinstance(value, Decimal):
        return money(value)
    if isinstance(value, date):
        return day_month_year(value)
    if isinstance(value, int) and kind == "number":
        return f"{value:,}"
    return str(value)


def _cell_class(kind: ColumnKind) -> str:
    return {"number": "num", "money": "num", "date": "date"}.get(kind, "")


def list_filename(report: ListReport, extension: str) -> str:
    return f"{report.report}.{extension}"


def list_html(report: ListReport) -> str:
    widest = max((len(t.columns) for t in report.tables), default=0)
    return render_html(
        "reports/list.html",
        report=report,
        orientation="landscape" if widest > 7 else "portrait",
        show=_shown,
        cell_class=_cell_class,
    )


def list_pdf(report: ListReport) -> bytes:
    return html_to_pdf(list_html(report))


def list_xlsx(report: ListReport) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    if sheet is None:  # a new workbook always has one sheet
        raise RuntimeError("openpyxl created a workbook without a sheet")
    sheet.title = report.title[:31]
    widest = max((len(t.columns) for t in report.tables), default=1)
    sheet.append([report.church_name])
    sheet.append([report.title])
    sheet["A1"].font = Font(bold=True, size=12)
    sheet["A2"].font = BOLD
    if report.confidential:
        sheet.append(["SIRI · CONFIDENTIAL"])
        sheet.cell(sheet.max_row, 1).font = Font(bold=True, color="B91C1C")
        if sheet.oddHeader is not None:  # printed on every page
            sheet.oddHeader.center.text = "SIRI · CONFIDENTIAL"
    if report.period:
        sheet.append([f"Kipindi: {report.period}"])
    for note in report.notes:
        sheet.append([note])

    def write(values: list[Cell], kinds: list[ColumnKind], bold: bool) -> None:
        sheet.append([None if v is None else v for v in values])
        r = sheet.max_row
        for c, kind in enumerate(kinds, start=1):
            cell = sheet.cell(r, c)
            cell.border = BOX
            cell.font = Font(bold=bold)
            if kind == "money":
                cell.number_format = MONEY_FORMAT
            elif kind == "date":
                cell.number_format = "DD/MM/YYYY"
            elif kind == "number":
                cell.number_format = "#,##0"

    for table in report.tables:
        sheet.append([])
        if table.title:
            sheet.append([table.title])
            sheet.cell(sheet.max_row, 1).font = BOLD
        kinds = [c.kind for c in table.columns]
        sheet.append([c.label for c in table.columns])
        for cell in sheet[sheet.max_row]:
            cell.font, cell.fill, cell.border = BOLD, SHADE, BOX
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        for row in table.rows:
            write(row, kinds, bold=False)
        if not table.rows:
            sheet.append(["Hakuna cha kuonyesha."])
        if table.total:
            write(table.total, kinds, bold=True)

    if report.signers:
        sheet.append([])
        for s in report.signers:
            sheet.append([s.role, s.name or "______________________", "Sahihi: __________"])
            sheet.cell(sheet.max_row, 1).font = BOLD

    for col in range(1, widest + 1):
        sheet.column_dimensions[get_column_letter(col)].width = 8 if col == 1 else 20
    sheet.page_setup.orientation = "landscape" if widest > 7 else "portrait"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    return workbook_bytes(workbook)
