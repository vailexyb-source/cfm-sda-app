"""The printed lists (leadership, membership, assets): one body, PDF and Excel."""

import io
import os
from datetime import date
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from app.core.errors import ApiError
from app.modules.reports import render
from app.modules.reports.schemas import ListReport, ReportColumn, ReportTable, Signer


def sample() -> ListReport:
    return ListReport(
        report="assets-register-2026-12-16",
        title="DAFTARI LA MALI ZA KANISA",
        church_name="Kanisa la Waadventista wa Sabato Mikongeni",
        period=None,
        notes=["Hadi 16/12/2026."],
        tables=[
            ReportTable(
                columns=[
                    ReportColumn(label="Na.", kind="number"),
                    ReportColumn(label="Jina"),
                    ReportColumn(label="Tarehe", kind="date"),
                    ReportColumn(label="Thamani (TZS)", kind="money"),
                ],
                rows=[
                    [1, "<b>Kinanda</b>", date(2026, 3, 1), Decimal("1250000.00")],
                    [2, '=HYPERLINK("x")', None, None],
                ],
                total=["JUMLA", None, None, Decimal("1250000.00")],
            ),
            ReportTable(title="MUHTASARI", columns=[ReportColumn(label="Kundi")], rows=[]),
        ],
        signers=[Signer(role="Mhazini", name="Neema Mushi"), Signer(role="Mchungaji")],
        generated_on=date(2026, 12, 16),
    )


def test_html_formats_and_escapes() -> None:
    html = render.list_html(sample())
    assert "&lt;b&gt;Kinanda&lt;/b&gt;" in html
    assert "<b>Kinanda" not in html
    assert "1,250,000.00" in html
    assert "01/03/2026" in html
    assert "Hakuna cha kuonyesha." in html  # the empty summary table
    assert "Neema Mushi" in html and "Mchungaji" in html
    assert "A4 portrait" in html  # four columns fit standing up


def test_confidential_lists_are_marked() -> None:
    plain = render.list_html(sample())
    assert "SIRI" not in plain
    secret = sample()
    secret.confidential = True
    html = render.list_html(secret)
    assert 'class="watermark">SIRI<' in html
    assert "SIRI · CONFIDENTIAL" in html
    sheet = load_workbook(io.BytesIO(render.list_xlsx(secret))).active
    assert sheet is not None
    assert sheet["A3"].value == "SIRI · CONFIDENTIAL"
    assert "SIRI" in sheet.oddHeader.center.text


def test_wide_lists_print_landscape() -> None:
    report = sample()
    report.tables[0].columns = [ReportColumn(label=str(i)) for i in range(9)]
    assert "A4 landscape" in render.list_html(report)


def test_excel_keeps_types_and_formula_text() -> None:
    sheet = load_workbook(io.BytesIO(render.list_xlsx(sample()))).active
    assert sheet is not None
    rows = {r[1]: r for r in sheet.iter_rows(values_only=True) if len(r) > 1}
    kinanda = rows["<b>Kinanda</b>"]
    assert kinanda[2].date() == date(2026, 3, 1)
    assert kinanda[3] == 1250000
    # Typed into the app as text, it must stay text in Excel.
    assert rows['=HYPERLINK("x")'][1] == '=HYPERLINK("x")'
    for row in sheet.iter_rows():
        for cell in row:
            assert cell.data_type != "f"
    money_cells = [c for row in sheet.iter_rows() for c in row if c.value == 1250000]
    assert all(c.number_format == "#,##0.00" for c in money_cells)
    assert render.list_filename(sample(), "xlsx") == "assets-register-2026-12-16.xlsx"


def test_pdf_or_clear_error() -> None:
    try:
        pdf = render.list_pdf(sample())
    except ApiError as exc:  # no Pango on this machine
        assert exc.status == 503
        if os.environ.get("REQUIRE_PDF"):
            raise
        pytest.skip("WeasyPrint system libraries are not installed here")
    assert pdf.startswith(b"%PDF")
