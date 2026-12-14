"""The baptism certificate template (BR-BAP-04), rendered without a database."""

from datetime import date
from types import SimpleNamespace

from app.core.exports import render_html


def render(**overrides: object) -> str:
    context: dict[str, object] = {
        "record": SimpleNamespace(
            certificate_no="UB-2026-0003",
            member_name="Neema <script>alert(1)</script> Mwakalinga",
            date_of_birth=date(2010, 3, 4),
            event_date=date(2026, 12, 5),
            location="Mto Themi",
            officiating_pastor="Mch. Laizer",
        ),
        "profile": SimpleNamespace(
            name="Kanisa la Mikocheni", district_name="Mikocheni", conference_name="ETC"
        ),
        "clerk": "Anna Mollel",
        **overrides,
    }
    return render_html("certificates/baptism.html", **context)


def test_certificate_names_person_date_place_pastor_and_clerk() -> None:
    html = render()
    for text in (
        "CHETI CHA UBATIZO",
        "UB-2026-0003",
        "04/03/2010",
        "05/12/2026",
        "Mto Themi",
        "Mch. Laizer",
        "Kanisa la Mikocheni",
        "Karani wa Kanisa: Anna Mollel",
    ):
        assert text in html, text


def test_certificate_escapes_names() -> None:
    html = render()
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_certificate_without_birth_date_or_clerk() -> None:
    record = SimpleNamespace(
        certificate_no="UB-2026-0004",
        member_name="Daudi Kimaro",
        date_of_birth=None,
        event_date=date(2026, 12, 5),
        location="Kanisani",
        officiating_pastor="Mch. Laizer",
    )
    html = render(record=record, clerk=None)
    assert "aliyezaliwa" not in html
    assert "Karani wa Kanisa</div>" in html
