"""Email / SMTP delivery service for approved external communications."""

import logging
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass
class EmailDeliveryResult:
    delivered: bool
    mode: str
    recipient: str
    subject: str
    detail: str


def _sanitize_header(value: str) -> str:
    return value.replace("\r", " ").replace("\n", " ").strip()


def send_email_message(*, recipient: str, subject: str, body: str) -> EmailDeliveryResult:
    """Deliver an approved communication via configured SMTP or local outbox mode."""
    settings = get_settings()
    mode = settings.email_provider
    safe_recipient = _sanitize_header(recipient)
    safe_subject = _sanitize_header(subject)
    safe_from = _sanitize_header(settings.smtp_from_email)

    if mode != "smtp":
        logger.info(
            "Local email outbox recorded communication",
            extra={"extra_fields": {"recipient": safe_recipient, "subject": safe_subject}},
        )
        return EmailDeliveryResult(
            delivered=True,
            mode="local",
            recipient=safe_recipient,
            subject=safe_subject,
            detail="Recorded in local outbox (EMAIL_PROVIDER=local).",
        )

    if not settings.smtp_host.strip():
        raise RuntimeError("SMTP_HOST must be configured when EMAIL_PROVIDER=smtp.")

    msg = EmailMessage()
    msg["From"] = safe_from
    msg["To"] = safe_recipient
    msg["Subject"] = safe_subject
    msg.set_content(body)

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
        if settings.smtp_use_tls:
            server.starttls()
        if settings.smtp_user.strip():
            server.login(settings.smtp_user, settings.smtp_password)
        server.send_message(msg)

    logger.info(
        "SMTP email dispatched",
        extra={"extra_fields": {"recipient": safe_recipient, "subject": safe_subject, "smtp_host": settings.smtp_host}},
    )
    return EmailDeliveryResult(
        delivered=True,
        mode="smtp",
        recipient=recipient,
        subject=subject,
        detail=f"Dispatched via SMTP ({settings.smtp_host}:{settings.smtp_port}).",
    )
