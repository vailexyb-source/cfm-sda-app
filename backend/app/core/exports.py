"""PDF and Excel output shared by reports and exports (System Design §5).

PDFs are Jinja2 HTML templates printed by WeasyPrint. WeasyPrint needs the Pango
libraries from the operating system (apt on the server). It is imported only when a PDF
is asked for, so the API still starts, and every other endpoint works, on a machine
without them (e.g. a Windows development PC): a PDF request there gets a clear 503.

Excel files hold values only (no formulas). Text that starts with "=" would otherwise
be written as a formula, so every formula cell is turned back into text before saving
(Security §6, A03: formula injection through names typed into the app).
"""

import io
from datetime import date
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import Response
from jinja2 import Environment, FileSystemLoader, select_autoescape
from openpyxl import Workbook

from app.core.errors import ApiError

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
PDF = "application/pdf"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

MONTHS_SW = (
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


def money(value: Decimal) -> str:
    """1234567.5 → "1,234,567.50" (the workbook's style; minus sign kept)."""
    return f"{value:,.2f}"


def day_month_year(value: date) -> str:
    return value.strftime("%d/%m/%Y")


@lru_cache
def _templates() -> Environment:
    env = Environment(
        loader=FileSystemLoader(TEMPLATES_DIR),
        autoescape=select_autoescape(["html"], default_for_string=True),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["money"] = money
    env.filters["dmy"] = day_month_year
    return env


def render_html(template: str, **context: Any) -> str:
    return _templates().get_template(template).render(**context)


def pdf_unavailable() -> ApiError:
    return ApiError(
        503,
        "PDF_UNAVAILABLE",
        "PDF output is not available on this server",
        "The WeasyPrint system libraries (Pango) are not installed.",
    )


def html_to_pdf(html: str) -> bytes:
    try:
        from weasyprint import HTML  # imported here: it needs system libraries, see above
    except OSError as exc:
        raise pdf_unavailable() from exc
    pdf = HTML(string=html, base_url=str(TEMPLATES_DIR)).write_pdf()
    if not isinstance(pdf, bytes):  # None only when a target file is given
        raise RuntimeError("WeasyPrint returned no PDF")
    return pdf


def workbook_bytes(workbook: Workbook) -> bytes:
    """Save with every cell as a value: a text that looks like a formula stays text."""
    for sheet in workbook.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                if cell.data_type == "f":
                    cell.data_type = "s"
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def attachment(content: bytes, media_type: str, filename: str) -> Response:
    return Response(
        content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
