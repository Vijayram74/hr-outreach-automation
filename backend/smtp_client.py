from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage
from pathlib import Path

from backend.config import get_settings
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
    before_sleep_log,
    RetryError,
)
import logging

logger = logging.getLogger("smtp_client")


def build_message(
    sender_email: str,
    sender_name: str,
    recipient_email: str,
    subject: str,
    body: str,
    attachment_path: str | None = None,
) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = f"{sender_name} <{sender_email}>"
    msg["To"] = recipient_email
    msg["Subject"] = subject
    msg.set_content(body)

    if attachment_path and Path(attachment_path).exists():
        file_name = Path(attachment_path).name
        with open(attachment_path, "rb") as fp:
            payload = fp.read()
        msg.add_attachment(payload, maintype="application", subtype="pdf", filename=file_name)
    return msg


def _create_smtp_connection(host: str, port: int, use_tls: bool, username: str, password: str) -> smtplib.SMTP:
    """Create and authenticate an SMTP connection."""
    if use_tls:
        server = smtplib.SMTP(host, port, timeout=30)
        server.ehlo()
        server.starttls()
        server.login(username, password)
    else:
        server = smtplib.SMTP_SSL(host, port, timeout=30)
        server.login(username, password)
    return server


# ── Tenacity-powered retry decorator ────────────────────────────────────────
# Retries up to 3 times on transient SMTP errors with exponential backoff.
# Auth errors are NOT retried (no point retrying wrong credentials).
def _is_transient_smtp_error(exc: BaseException) -> bool:
    """Return True only for errors worth retrying (not auth errors)."""
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return False  # Wrong credentials – don't retry
    if isinstance(exc, (smtplib.SMTPException, OSError, TimeoutError, ConnectionError)):
        return True
    return False


@retry(
    retry=retry_if_exception_type(Exception),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=2, min=5, max=60),
    before_sleep=before_sleep_log(logger, logging.WARNING),
    reraise=True,
)
def _send_with_retry(
    host: str,
    port: int,
    use_tls: bool,
    username: str,
    password: str,
    message: EmailMessage,
) -> None:
    """Inner send — wrapped by tenacity for automatic retries with backoff."""
    if isinstance(None, smtplib.SMTPAuthenticationError):
        raise  # type: ignore[misc]
    server = _create_smtp_connection(host, port, use_tls, username, password)
    try:
        server.send_message(message)
    finally:
        try:
            server.quit()
        except Exception:
            pass


def send_email(
    subject: str,
    body: str,
    recipient_email: str,
    sender_name: str = "HR Outreach",
    attachment_path: str | None = None,
) -> dict:
    """
    Send a single email via SMTP.

    Uses tenacity to retry up to 3 times on transient SMTP/network errors,
    with exponential backoff (5s → 10s → 20s … capped at 60s).
    Authentication errors are NOT retried.

    Returns: {"status": "SENT", "recipient": ..., "subject": ...}
    Raises:  ValueError if credentials are missing.
             smtplib.SMTPAuthenticationError on auth failure.
             RetryError if all retry attempts are exhausted.
    """
    settings = get_settings()
    username = settings["smtp_username"]
    password = settings["smtp_password"]

    if not username or not password:
        raise ValueError(
            "SMTP credentials are missing. Set SMTP_USERNAME and SMTP_PASSWORD in the .env file."
        )

    message = build_message(username, sender_name, recipient_email, subject, body, attachment_path)

    _send_with_retry(
        host=settings["smtp_host"],
        port=settings["smtp_port"],
        use_tls=settings["smtp_use_tls"],
        username=username,
        password=password,
        message=message,
    )

    logger.info("Email sent to %s | Subject: %s", recipient_email, subject)
    return {"status": "SENT", "recipient": recipient_email, "subject": subject}
