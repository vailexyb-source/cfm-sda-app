"""The transfer letter template (BR-TRF-04), rendered without a database."""

from datetime import date
from types import SimpleNamespace

from app.core.exports import render_html


def render(**overrides: object) -> str:
    member = SimpleNamespace(
        member_no="MKG-00012",
        date_of_birth=date(1990, 3, 4),
        baptism_date=date(2005, 6, 11),
        baptism_place="Mto Themi",
        baptized_by="Mch. Laizer",
        join_date=None,
    )
    context: dict[str, object] = {
        "transfer": SimpleNamespace(
            letter_no="BU-2026-0007", board_vote_date=date(2026, 11, 28), board_minute_ref="Bodi 7"
        ),
        "member": member,
        "member_name": "Neema <script>alert(1)</script> Mwakalinga",
        "gender": "Ke",
        "marital": None,
        "church": SimpleNamespace(
            name="Kanisa la Ngarenaro",
            district_name="Arusha",
            conference_name="NETC",
            address=None,
        ),
        "profile": SimpleNamespace(
            name="Kanisa la Mikocheni",
            district_name="Mikocheni",
            conference_name="ETC",
            address="S.L.P. 1",
            phone="+255712000000",
            email=None,
        ),
        "clerk": "Anna Mollel",
        "letter_date": date(2026, 12, 1),
        **overrides,
    }
    return render_html("letters/transfer.html", **context)


def test_letter_names_member_church_dates_and_clerk() -> None:
    html = render()
    for text in (
        "BU-2026-0007",
        "01/12/2026",
        "28/11/2026",
        "Bodi 7",
        "MKG-00012",
        "11/06/2005, Mto Themi",
        "Kanisa la Ngarenaro",
        "Kanisa la Mikocheni",
        "Karani wa Kanisa: Anna Mollel",
    ):
        assert text in html, text
    assert "Hali ya ndoa" not in html  # left out when not recorded


def test_letter_escapes_typed_text() -> None:
    html = render()
    assert "&lt;script&gt;" in html
    assert "<script>" not in html


def test_letter_without_a_current_clerk_leaves_the_line_blank() -> None:
    assert "Karani wa Kanisa</div>" in render(clerk=None)
