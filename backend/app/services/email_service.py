from __future__ import annotations

import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

from app.core.config import BASE_DIR, settings


def send_email(to_email: str, subject: str, body_text: str) -> bool:
    """
    Send an email via SMTP when configured; otherwise write to a local dev outbox log
    so invitation/activation and password reset workflows remain testable offline.
    """
    if settings.SMTP_HOST:
        try:
            msg = EmailMessage()
            msg["From"] = settings.SMTP_FROM_EMAIL
            msg["To"] = to_email
            msg["Subject"] = subject
            msg.set_content(body_text)
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
                if settings.SMTP_USE_TLS:
                    server.starttls()
                if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                    server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                server.send_message(msg)
            return True
        except Exception:
            # Fall through to outbox log to avoid crashing onboarding requests
            pass

    outbox_path = Path(BASE_DIR) / "backend" / "outbox.log"
    outbox_path.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).isoformat()
    with outbox_path.open("a", encoding="utf-8") as fh:
        fh.write(
            f"\n[{timestamp}] TO: {to_email} | SUBJECT: {subject}\n{body_text}\n{'-' * 60}\n"
        )
    return False
