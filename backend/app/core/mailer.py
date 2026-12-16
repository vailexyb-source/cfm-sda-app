"""Plain-text email for the scheduled alerts, through the church's SMTP account.

Uses the standard library in a worker thread, so a slow mail server never blocks the
event loop. Without SMTP_HOST nothing is sent and `send` says so: notifications are
still kept in the app. Port 465 uses SSL from the start; other ports STARTTLS unless
SMTP_STARTTLS is false (a local relay).
"""

import asyncio
import smtplib
import ssl
from email.message import EmailMessage

import structlog

from app.core.config import Settings, get_settings

log = structlog.get_logger()
TIMEOUT_SECONDS = 30


def configured(settings: Settings | None = None) -> bool:
    return bool((settings or get_settings()).smtp_host)


def _send(settings: Settings, to: str, subject: str, body: str) -> None:
    message = EmailMessage()
    message["From"] = settings.smtp_from or settings.smtp_user
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    context = ssl.create_default_context()
    smtp: smtplib.SMTP
    if settings.smtp_port == 465:
        smtp = smtplib.SMTP_SSL(
            settings.smtp_host, settings.smtp_port, timeout=TIMEOUT_SECONDS, context=context
        )
    else:
        smtp = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=TIMEOUT_SECONDS)
    with smtp:
        if settings.smtp_port != 465 and settings.smtp_starttls:
            smtp.starttls(context=context)
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password.get_secret_value())
        smtp.send_message(message)


async def send(to: str, subject: str, body: str) -> bool:
    """True when the message was handed to the mail server."""
    settings = get_settings()
    if not configured(settings):
        return False
    try:
        await asyncio.to_thread(_send, settings, to, subject, body)
    except (OSError, smtplib.SMTPException) as exc:
        log.warning("email_failed", to_domain=to.rpartition("@")[2], error=type(exc).__name__)
        return False
    return True
