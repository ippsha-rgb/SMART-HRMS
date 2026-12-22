from __future__ import annotations

import logging
import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

from app.core.config import BASE_DIR, IS_VERCEL, settings

logger = logging.getLogger("smart_hrms")


def _write_outbox(to_email: str, subject: str, body_text: str) -> None:
    outbox_path = Path("/tmp/outbox.log") if IS_VERCEL else Path(BASE_DIR) / "backend" / "outbox.log"
    try:
        outbox_path.parent.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).isoformat()
        with outbox_path.open("a", encoding="utf-8") as fh:
            fh.write(
                f"\n[{timestamp}] TO: {to_email} | SUBJECT: {subject}\n{body_text}\n{'-' * 60}\n"
            )
    except OSError:
        logger.warning("Could not write fallback outbox log at %s", outbox_path)


def send_email_detailed(to_email: str, subject: str, body_text: str) -> tuple[bool, str | None]:
    """
    Send an email via SMTP when configured.
    Returns (sent, error_message). Supports both STARTTLS (587) and SSL (465).
    Strips spaces from Gmail App Passwords and logs failures clearly.
    """
    host = (settings.SMTP_HOST or "").strip()
    username = (settings.SMTP_USERNAME or "").strip()
    password = (settings.SMTP_PASSWORD or "").replace(" ", "").strip()
    from_email = (settings.SMTP_FROM_EMAIL or username or "no-reply@smarthrms.local").strip()
    port = int(settings.SMTP_PORT or 587)

    if not host:
        _write_outbox(to_email, subject, body_text)
        return (False, "SMTP_HOST is not configured on the server.")

    if not username or not password:
        _write_outbox(to_email, subject, body_text)
        return (False, "SMTP_USERNAME or SMTP_PASSWORD is missing on the server.")

    try:
        msg = EmailMessage()
        msg["From"] = from_email
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.set_content(body_text)

        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=15) as server:
                server.login(username, password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=15) as server:
                server.ehlo()
                if settings.SMTP_USE_TLS:
                    server.starttls()
                    server.ehlo()
                server.login(username, password)
                server.send_message(msg)
        return (True, None)
    except Exception as exc:
        logger.exception("SMTP email delivery failed for %s; falling back to outbox.log", to_email)
        _write_outbox(to_email, subject, body_text)
        return (False, str(exc))


def send_email(to_email: str, subject: str, body_text: str) -> bool:
    """Backward-compatible wrapper returning True when SMTP delivery succeeded."""
    sent, _err = send_email_detailed(to_email, subject, body_text)
    return sent
