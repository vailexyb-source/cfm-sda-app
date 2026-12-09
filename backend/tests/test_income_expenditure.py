"""Income & Expenditure vs Budget: the Excel and PDF renderings (no database)."""

import io
from datetime import UTC, date, datetime
from decimal import Decimal

from openpyxl import load_workbook

from app.core.exports import render_html
from app.modules.reports import render
from app.modules.reports.schemas import (
    BudgetLineYtd,
    BudgetSection,
    BudgetUsed,
    IncomeExpenditureReport,
)

D = Decimal


def _section(*lines: BudgetLineYtd) -> BudgetSection:
    return BudgetSection(
        lines=list(lines),
        actual=sum((x.actual for x in lines), D("0.00")),
        budget_annual=sum((x.budget_annual for x in lines), D("0.00")),
        budget_ytd=sum((x.budget_ytd for x in lines), D("0.00")),
        variance=sum((x.variance for x in lines), D("0.00")),
    )


def _line(name: str, actual: str, annual: str, ytd: str, variance: str) -> BudgetLineYtd:
    return BudgetLineYtd(
        code=None,
        name_sw=name,
        name_en=name,
        actual=D(actual),
        budget_annual=D(annual),
        budget_ytd=D(ytd),
        variance=D(variance),
    )


def sample(*, budget: bool = True, bank: bool = True) -> IncomeExpenditureReport:
    return IncomeExpenditureReport(
        year=2026,
        month=11,
        church_name="Kanisa la Mfano",
        fiscal_year=2026,
        fiscal_start=date(2026, 1, 1),
        through=date(2026, 11, 30),
        months_elapsed=11,
        budget=BudgetUsed(id=1, revision_no=0, board_minute_ref="BK-7/2026") if budget else None,
        conference=_section(_line("Zaka", "1000000", "1200000", "1100000", "-100000")),
        local=_section(
            _line("Sadaka ya Pamoja", "300000", "300000", "275000", "25000"),
            _line("<script>Kwaya</script>", "1000", "0", "0", "1000"),
        ),
        expense=_section(_line("Muziki", "50000", "120000", "110000", "60000")),
        balance=D("251000"),
        bank_balance=D("250000") if bank else None,
        bank_as_of=date(2026, 11, 28) if bank else None,
        bank_missing=0 if bank else 1,
        reconciliation_difference=D("-1000") if bank else None,
        generated_at=datetime(2026, 12, 1, 8, 0, tzinfo=UTC),
    )


def test_excel_layout() -> None:
    sheet = load_workbook(io.BytesIO(render.income_expenditure_xlsx(sample()))).active
    assert sheet is not None
    assert sheet["A1"].value == render.YTD_TITLE
    assert "mwezi 11" in sheet["A3"].value
    assert sheet["A4"].value == "Bajeti ya 2026, marekebisho 0, kumb. BK-7/2026"
    rows = [[c.value for c in r] for r in sheet.iter_rows(min_row=6)]
    names = [r[0] for r in rows]
    for _, title in render.YTD_SECTIONS:
        assert title in names
    by_label = {r[0]: r for r in rows if r[0]}
    assert by_label["Zaka"][1:5] == [1000000, 1200000, 1100000, -100000]
    assert by_label["Muziki"][4] == 60000
    assert [r[1] for r in rows if r[0] == "JUMLA"] == [1000000, 301000, 50000]
    assert by_label["SALIO HALISI BENKI"][1] == 250000
    assert by_label["TOFAUTI (benki - salio)"][1] == -1000


def test_excel_without_budget_or_bank() -> None:
    report = sample(budget=False, bank=False)
    sheet = load_workbook(io.BytesIO(render.income_expenditure_xlsx(report))).active
    assert sheet is not None
    assert sheet["A4"].value == "Hakuna bajeti iliyoidhinishwa kwa mwaka huu."
    rows = {r[0].value: r for r in sheet.iter_rows() if r[0].value}
    assert rows["SALIO HALISI BENKI"][1].value == "Haijaandikwa"
    assert "TOFAUTI (benki - salio)" not in rows


def test_pdf_template_escapes_and_marks_negative() -> None:
    report = sample()
    html = render_html(
        "reports/income_expenditure.html",
        report=report,
        title=render.YTD_TITLE,
        period=render.ytd_period(report),
        sections=[(name, getattr(report, key)) for key, name in render.YTD_SECTIONS],
        headings=render.YTD_HEADINGS,
        budget_note="Bajeti",
    )
    assert "&lt;script&gt;Kwaya&lt;/script&gt;" in html
    assert "<script>" not in html
    assert "1,100,000.00" in html
    assert 'class="num negative">-100,000.00' in html
    assert "Novemba 2026" in html
    assert render.ytd_filename(report, "pdf") == "mapato-na-matumizi-2026-11.pdf"
