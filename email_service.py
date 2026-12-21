from __future__ import annotations

import logging
import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

from app.core.config import BASE_DIR, IS_VERCEL, settings

logger = logging.getLogger("smart_hrms")


def send_email(to_email: str, subject: str, body_text: str) -> bool:
    """
    Send an email via SMTP when configured; otherwise write to a local dev outbox log
    so invitation/activation and password reset workflows remain testable offline.
    """
    if settings.SMTP_HOST:
        try:
            msg = EmailMessage()
            msg["From"] = settings.SMTP_FROM_EMAIL or settings.SMTP_USERNAME
            msg["To"] = to_email
            msg["Subject"] = subject
            msg.set_content(body_text)
            password = (settings.SMTP_PASSWORD or "").replace(" ", "")
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
                if settings.SMTP_USE_TLS:
                    server.starttls()
                if settings.SMTP_USERNAME and password:
                    server.login(settings.SMTP_USERNAME, password)
                server.send_message(msg)
            return True
        except Exception:
            logger.exception("SMTP email delivery failed for %s; falling back to outbox.log", to_email)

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
    return False
