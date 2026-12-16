"""Scheduled jobs: alert texts, who hears about which asset, and the mailer."""

import smtplib
from datetime import date
from typing import Any, ClassVar

import pytest

from app.core import mailer
from app.core.config import get_settings
from app.jobs import asset_expiry, scheduler
from app.modules.assets.models import Asset, ExpiryType
from app.modules.notifications.models import ExpiryStage
from app.modules.users.models import User


def asset(**fields: Any) -> Asset:
    return Asset(
        id=7,
        name="Gari la kanisa",
        asset_tag="MKG-VEH-0001",
        expiry_date=date(2026, 12, 20),
        expiry_type=ExpiryType.INSURANCE,
        **fields,
    )


def test_titles_in_each_language() -> None:
    a = asset()
    assert asset_expiry.title("sw", ExpiryStage.EXPIRING, a) == (
        "Bima ya Gari la kanisa (MKG-VEH-0001) inaisha 20/12/2026"
    )
    assert asset_expiry.title("sw", ExpiryStage.EXPIRED, a) == (
        "Bima ya Gari la kanisa (MKG-VEH-0001) imekwisha tangu 20/12/2026"
    )
    assert asset_expiry.title("en", ExpiryStage.EXPIRED, a) == (
        "Insurance for Gari la kanisa (MKG-VEH-0001) expired on 20/12/2026"
    )
    assert asset_expiry.subject("sw", 1) == "Mali 1 inahitaji kuangaliwa"
    assert asset_expiry.subject("en", 3) == "3 assets need attention"


def test_who_hears_about_an_asset() -> None:
    readers = asset_expiry.Readers(managers={1}, custodians={50: 3})
    readers.by_department[9].add(2)
    assert readers.of(asset(department_id=9, custodian_member_id=50)) == {1, 2, 3}
    assert readers.of(asset(department_id=4, custodian_member_id=51)) == {1}
    assert readers.of(asset()) == {1}


def test_email_lists_the_assets_with_links() -> None:
    user = User(full_name="Neema Mushi")
    body = asset_expiry.email_body("sw", user, [("Bima ya Gari inaisha", "/assets/7")])
    base = get_settings().app_base_url.rstrip("/")
    assert "Habari Neema Mushi" in body
    assert f"- Bima ya Gari inaisha\n  {base}/assets/7" in body


async def test_no_email_without_smtp(monkeypatch: pytest.MonkeyPatch) -> None:
    unset = get_settings().model_copy(update={"smtp_host": ""})
    monkeypatch.setattr(mailer, "get_settings", lambda: unset)
    assert mailer.configured(unset) is False
    assert await mailer.send("a@example.org", "x", "y") is False


class FakeSMTP:
    sent: ClassVar[list["FakeSMTP"]] = []

    def __init__(self, host: str, port: int, timeout: int) -> None:
        self.calls: list[str] = [f"connect {host}:{port}"]
        FakeSMTP.sent.append(self)

    def __enter__(self) -> "FakeSMTP":
        return self

    def __exit__(self, *_: object) -> None:
        self.calls.append("quit")

    def starttls(self, context: object) -> None:
        self.calls.append("starttls")

    def login(self, user: str, password: str) -> None:
        self.calls.append(f"login {user}")

    def send_message(self, message: Any) -> None:
        self.calls.append(f"send {message['To']} {message['Subject']} from {message['From']}")


async def test_email_goes_through_starttls(monkeypatch: pytest.MonkeyPatch) -> None:
    configured = get_settings().model_copy(
        update={"smtp_host": "mail.example.org", "smtp_port": 587, "smtp_user": "hazina@x.org"}
    )
    monkeypatch.setattr(mailer, "get_settings", lambda: configured)
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    FakeSMTP.sent = []
    assert await mailer.send("neema@example.org", "Mali 1", "body") is True
    assert FakeSMTP.sent[0].calls == [
        "connect mail.example.org:587",
        "starttls",
        "login hazina@x.org",
        "send neema@example.org Mali 1 from hazina@x.org",
        "quit",
    ]


async def test_a_failing_mail_server_is_not_fatal(monkeypatch: pytest.MonkeyPatch) -> None:
    configured = get_settings().model_copy(update={"smtp_host": "mail.example.org"})
    monkeypatch.setattr(mailer, "get_settings", lambda: configured)

    def refuse(*_: object, **__: object) -> None:
        raise ConnectionRefusedError

    monkeypatch.setattr(smtplib, "SMTP", refuse)
    assert await mailer.send("neema@example.org", "x", "y") is False


def test_jobs_and_times() -> None:
    assert [(j.name, f"{j.at:%H:%M}") for j in scheduler.JOBS] == [
        ("token-cleanup", "03:30"),
        ("asset-expiry", "06:00"),
    ]
    with pytest.raises(KeyError):
        scheduler.by_name("nothing")
