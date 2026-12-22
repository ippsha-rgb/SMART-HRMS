from __future__ import annotations

import logging
import smtplib
import ssl
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Any

import httpx

from app.core.config import BASE_DIR, IS_VERCEL, settings

logger = logging.getLogger("smart_hrms")


def _clean(val: str | None, *, strip_spaces: bool = False) -> str:
    """Trim whitespace, newlines, and accidental surrounding quotes from env vars."""
    s = (val or "").strip().strip('"').strip("'").replace("\r", "").replace("\n", "").strip()
    if strip_spaces:
        s = s.replace(" ", "")
    return s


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


def get_email_diagnostics() -> dict[str, Any]:
    """Return non-secret diagnostics for Admin email troubleshooting."""
    brevo = _clean(settings.BREVO_API_KEY)
    resend = _clean(settings.RESEND_API_KEY)
    host = _clean(settings.SMTP_HOST)
    username = _clean(settings.SMTP_USERNAME)
    password = _clean(settings.SMTP_PASSWORD, strip_spaces=True)
    from_email = _clean(settings.SMTP_FROM_EMAIL)
    provider = "brevo" if brevo else ("resend" if resend else ("smtp" if host else "none"))
    return {
        "provider": provider,
        "smtp_host": host or None,
        "smtp_port": int(settings.SMTP_PORT or 587),
        "smtp_username_preview": (
            f"{username[:3]}***@{username.split('@')[-1]}" if "@" in username else ("<invalid-no-@>" if username else None)
        ),
        "smtp_password_length": len(password),
        "smtp_from_email": from_email or None,
        "brevo_configured": bool(brevo),
        "resend_configured": bool(resend),
    }


def _send_via_brevo(api_key: str, from_email: str, to_email: str, subject: str, body_text: str) -> tuple[bool, str | None]:
    try:
        with httpx.Client(timeout=15) as client:
            resp = client.post(
                "https://api.brevo.com/v3/smtp/email",
                headers={
                    "api-key": api_key,
                    "content-type": "application/json",
                    "accept": "application/json",
                },
                json={
                    "sender": {"name": settings.APP_NAME, "email": from_email},
                    "to": [{"email": to_email}],
                    "subject": subject,
                    "textContent": body_text,
                },
            )
        if 200 <= resp.status_code < 300:
            return (True, None)
        return (False, f"[brevo:{resp.status_code}] {resp.text[:220]}")
    except Exception as exc:
        logger.exception("Brevo API delivery failed for %s", to_email)
        return (False, f"[brevo] {exc}")


def _send_via_resend(api_key: str, from_email: str, to_email: str, subject: str, body_text: str) -> tuple[bool, str | None]:
    try:
        with httpx.Client(timeout=15) as client:
            resp = client.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": f"{settings.APP_NAME} <{from_email}>",
                    "to": [to_email],
                    "subject": subject,
                    "text": body_text,
                },
            )
        if 200 <= resp.status_code < 300:
            return (True, None)
        return (False, f"[resend:{resp.status_code}] {resp.text[:220]}")
    except Exception as exc:
        logger.exception("Resend API delivery failed for %s", to_email)
        return (False, f"[resend] {exc}")


def send_email_detailed(to_email: str, subject: str, body_text: str) -> tuple[bool, str | None]:
    """
    Send an email using the best configured provider:
    1. Brevo HTTPS API (BREVO_API_KEY) — free 300/day to any recipient, works on Vercel
    2. Resend HTTPS API (RESEND_API_KEY) — HTTPS 443, works on Vercel
    3. SMTP (SMTP_HOST/USER/PASSWORD) — supports STARTTLS (587) & implicit SSL (465)
    """
    brevo_key = _clean(settings.BREVO_API_KEY)
    resend_key = _clean(settings.RESEND_API_KEY)
    host = _clean(settings.SMTP_HOST)
    username = _clean(settings.SMTP_USERNAME)
    password = _clean(settings.SMTP_PASSWORD, strip_spaces=True)
    from_email = _clean(settings.SMTP_FROM_EMAIL) or username or "no-reply@smarthrms.local"
    port = int(settings.SMTP_PORT or 587)

    if brevo_key:
        sent, err = _send_via_brevo(brevo_key, from_email, to_email, subject, body_text)
        if not sent:
            _write_outbox(to_email, subject, body_text)
        return (sent, err)

    if resend_key:
        sent, err = _send_via_resend(resend_key, from_email, to_email, subject, body_text)
        if not sent:
            _write_outbox(to_email, subject, body_text)
        return (sent, err)

    if not host:
        _write_outbox(to_email, subject, body_text)
        return (False, "No email provider configured (set BREVO_API_KEY or SMTP_HOST).")

    if not username or not password:
        _write_outbox(to_email, subject, body_text)
        return (False, "SMTP_USERNAME or SMTP_PASSWORD is missing on the server.")

    if "@" not in username:
        _write_outbox(to_email, subject, body_text)
        return (False, f"SMTP_USERNAME looks invalid (missing '@' domain). Got length {len(username)}.")

    ssl_ctx = ssl.create_default_context()
    stage = "connect"
    try:
        msg = EmailMessage()
        msg["From"] = from_email
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.set_content(body_text)

        def _deliver(target_port: int, use_ssl: bool, initial_response_ok: bool = True) -> None:
            nonlocal stage
            stage = f"connect({host}:{target_port})"
            if use_ssl:
                with smtplib.SMTP_SSL(host, target_port, timeout=15, context=ssl_ctx) as server:
                    server.ehlo()
                    stage = f"login({target_port},pw_len={len(password)})"
                    server.login(username, password, initial_response_ok=initial_response_ok)
                    stage = f"send({target_port})"
                    server.send_message(msg)
            else:
                with smtplib.SMTP(host, target_port, timeout=15) as server:
                    server.ehlo()
                    if settings.SMTP_USE_TLS:
                        stage = f"starttls({target_port})"
                        server.starttls(context=ssl_ctx)
                        server.ehlo()
                    stage = f"login({target_port},pw_len={len(password)})"
                    server.login(username, password, initial_response_ok=initial_response_ok)
                    stage = f"send({target_port})"
                    server.send_message(msg)

        attempts = (
            [(465, True, True), (465, True, False), (587, False, True)]
            if port == 465
            else [(port, False, True), (465, True, True), (465, True, False)]
        )
        last_exc: Exception | None = None
        for target_port, use_ssl, init_ok in attempts:
            try:
                _deliver(target_port, use_ssl, initial_response_ok=init_ok)
                return (True, None)
            except smtplib.SMTPAuthenticationError:
                raise
            except (smtplib.SMTPServerDisconnected, TimeoutError, OSError) as exc:
                last_exc = exc
                logger.warning(
                    "SMTP attempt port=%s ssl=%s init_ok=%s failed at %s: %s",
                    target_port, use_ssl, init_ok, stage, exc,
                )
        if last_exc:
            raise last_exc
        return (False, "SMTP delivery failed with no error details.")
    except Exception as exc:
        logger.exception("SMTP email delivery failed at %s for %s; falling back to outbox.log", stage, to_email)
        _write_outbox(to_email, subject, body_text)
        return (False, f"[{stage}] {exc}")


def send_email(to_email: str, subject: str, body_text: str) -> bool:
    """Backward-compatible wrapper returning True when delivery succeeded."""
    sent, _err = send_email_detailed(to_email, subject, body_text)
    return sent
