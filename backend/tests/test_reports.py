"""Taarifa ya Mwezi: weeks of a month, and the Excel and PDF renderings (no database)."""

import io
import os
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from openpyxl import Workbook, load_workbook

from app.core.errors import ApiError
from app.core.exports import money, render_html, workbook_bytes
from app.modules.finance_config.models import FundType
from app.modules.receipts.models import BatchStatus, BatchType
from app.modules.reports import render
from app.modules.reports.schemas import (
    FundSection,
    MonthlyConferenceReport,
    PendingBatch,
    ReportLine,
    Signer,
)
from app.modules.reports.service import month_saturdays

D = Decimal


def test_month_saturdays() -> None:
    assert month_saturdays(2026, 11) == [date(2026, 11, d) for d in (7, 14, 21, 28)]
    assert month_saturdays(2026, 8) == [date(2026, 8, d) for d in (1, 8, 15, 22, 29)]
    for month in range(1, 13):
        weeks = month_saturdays(2027, month)
        assert len(weeks) in (4, 5)
        assert all(w.weekday() == 5 and w.month == month for w in weeks)


def test_money_format() -> None:
    assert money(D("1234567.5")) == "1,234,567.50"
    assert money(D("-800")) == "-800.00"
    assert money(D("0")) == "0.00"


def test_formula_text_stays_text() -> None:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet["A1"] = '=HYPERLINK("http://example.invalid")'
    sheet["A2"] = "+255712345678"
    back = load_workbook(io.BytesIO(workbook_bytes(workbook))).active
    assert back is not None
    assert back["A1"].data_type == "s"
    assert back["A1"].value == '=HYPERLINK("http://example.invalid")'
    assert back["A2"].value == "+255712345678"


def _section(
    fund_type: FundType, lines: list[tuple[str, list[str]]], banked: list[str]
) -> FundSection:
    report_lines = [
        ReportLine(
            fund_account_id=n,
            code=f"X{n}",
            name_sw=name,
            name_en=name,
            weeks=[D(a) for a in amounts],
            total=sum((D(a) for a in amounts), D(0)),
        )
        for n, (name, amounts) in enumerate(lines, start=1)
    ]
    collected = [sum((x.weeks[i] for x in report_lines), D(0)) for i in range(len(banked))]
    bank = [D(b) for b in banked]
    return FundSection(
        fund_type=fund_type,
        lines=report_lines,
        collected=collected,
        collected_total=sum(collected, D(0)),
        banked=bank,
        banked_total=sum(bank, D(0)),
        difference=[c - b for c, b in zip(collected, bank, strict=True)],
        difference_total=sum(collected, D(0)) - sum(bank, D(0)),
    )


def sample() -> MonthlyConferenceReport:
    trust = _section(
        FundType.CONFERENCE,
        [("Zaka", ["100000", "0", "50000", "0"]), ("Sadaka 58%", ["5800", "580", "0", "0"])],
        ["105800", "0", "50000", "0"],
    )
    local = _section(
        FundType.LOCAL,
        [
            ("Sadaka 42%", ["4200", "420", "0", "0"]),
            ("<script>Kwaya</script>", ["0", "0", "0", "900"]),
        ],
        ["4200", "0", "0", "0"],
    )
    income = [c + loc for c, loc in zip(trust.collected, local.collected, strict=True)]
    return MonthlyConferenceReport(
        year=2026,
        month=11,
        church_name="Kanisa la Mfano",
        district_name="Mtaa wa Mfano",
        conference_name="Southern-Eastern Tanzania Conference",
        weeks=month_saturdays(2026, 11),
        conference=trust,
        local=local,
        income=income,
        income_total=sum(income, D(0)),
        pending_batches=[
            PendingBatch(
                batch_id=9,
                week_ending_date=date(2026, 11, 28),
                batch_type=BatchType.SABBATH,
                description=None,
                status=BatchStatus.SUBMITTED,
            )
        ],
        signers=[
            Signer(role="Mhazini", name="Neema Mushi"),
            Signer(role="Mzee wa Kanisa"),  # no Head Elder recorded: the line stays blank
            Signer(role="Mchungaji", name="Mch. Daudi Mollel"),
        ],
        generated_at=datetime(2026, 12, 1, 8, 0, tzinfo=UTC),
    )


def test_excel_layout() -> None:
    report = sample()
    sheet = load_workbook(io.BytesIO(render.monthly_conference_xlsx(report))).active
    assert sheet is not None
    assert sheet["A3"].value == render.TITLE
    assert sheet["A6"].value == "Mwezi: Novemba 2026"
    assert [c.value for c in sheet[8]] == [
        "MAELEZO",
        "Wiki 1 (07/11/2026)",
        "Wiki 2 (14/11/2026)",
        "Wiki 3 (21/11/2026)",
        "Wiki 4 (28/11/2026)",
        "JUMLA",
    ]
    rows = [[c.value for c in r] for r in sheet.iter_rows(min_row=9)]
    by_label = {r[0]: r for r in rows if r[0]}
    assert by_label["FEDHA ZA AMANA"][0] == "FEDHA ZA AMANA"
    assert by_label["Zaka"][1:] == [100000, 0, 50000, 0, 150000]
    assert by_label["JUMLA YA MAPATO (AMANA + MAHALIA)"][-1] == 161900
    tofauti = [r for r in rows if r[0] == "TOFAUTI"]
    assert [r[-1] for r in tofauti] == [580, 1320]
    assert "ANGALIA" in str(by_label)
    assert sheet["B9"].number_format == "#,##0.00" or sheet["B10"].number_format == "#,##0.00"
    signers = {r[0]: r[1] for r in rows if r[0] in ("Mhazini", "Mzee wa Kanisa", "Mchungaji")}
    assert signers == {
        "Mhazini": "Jina: Neema Mushi",
        "Mzee wa Kanisa": "Jina: ______________________",
        "Mchungaji": "Jina: Mch. Daudi Mollel",
    }


def test_pdf_template_escapes_names_and_shows_pending() -> None:
    report = sample()
    html = render_html(
        "reports/monthly_conference.html",
        report=report,
        title=render.TITLE,
        period=render.period(report),
        sections=[("FEDHA ZA AMANA", report.conference), ("FEDHA ZA KANISA MAHALIA", report.local)],
        status_sw=render.STATUS_SW,
    )
    assert "&lt;script&gt;Kwaya&lt;/script&gt;" in html
    assert "<script>" not in html
    assert "161,900.00" in html
    assert "Imewasilishwa" in html
    assert "<strong>Mhazini</strong>: Neema Mushi" in html
    assert "<strong>Mchungaji</strong>: Mch. Daudi Mollel" in html
    # The Elder has no name yet, so the line asks for one.
    assert "<strong>Mzee wa Kanisa</strong></div>" in html
    assert html.count("Jina, sahihi na tarehe") == 1


def test_pdf_or_clear_error() -> None:
    try:
        pdf = render.monthly_conference_pdf(sample())
    except ApiError as exc:  # no Pango on this machine
        assert exc.status == 503
        assert exc.code == "PDF_UNAVAILABLE"
        if os.environ.get("REQUIRE_PDF"):
            raise
        pytest.skip("WeasyPrint system libraries are not installed here")
    assert pdf.startswith(b"%PDF")
