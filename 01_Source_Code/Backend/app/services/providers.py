"""Real message providers. Each returns (provider name, status, error).

status: SENT       a provider accepted the message
        SIMULATED  no provider is configured: nothing left the server, and every screen says so
        FAILED     the provider refused or could not be reached
Errors never contain the recipient, the message or credentials."""
import logging
import smtplib
from email.message import EmailMessage

import httpx

from app.config import settings

log = logging.getLogger("pratisaad.providers")


def email_configured() -> bool:
    return bool(settings.smtp_host and settings.smtp_from)


def twilio_configured(channel: str) -> bool:
    sender = settings.twilio_whatsapp_from if channel == "whatsapp" else settings.twilio_sms_from
    return bool(settings.twilio_account_sid and settings.twilio_auth_token and sender)


def status() -> dict:
    return {"email": email_configured(), "whatsapp": twilio_configured("whatsapp"), "sms": twilio_configured("sms")}


def send_email(to: str, subject: str, body: str) -> tuple[str, str, str | None]:
    if not email_configured():
        return "none", "SIMULATED", "No email provider configured"
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.smtp_from, to, subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=8) as s:
            if settings.smtp_starttls:
                s.starttls()
            if settings.smtp_user:
                s.login(settings.smtp_user, settings.smtp_password)
            s.send_message(msg)
        return "smtp", "SENT", None
    except (OSError, smtplib.SMTPException) as e:
        log.warning("email failed: %s", type(e).__name__)
        return "smtp", "FAILED", type(e).__name__


def send_twilio(channel: str, phone: str, body: str) -> tuple[str, str, str | None]:
    """channel 'whatsapp' or 'sms'; phone is a 10-digit Indian mobile number (or already +91...)."""
    if not twilio_configured(channel):
        return "none", "SIMULATED", f"No {channel} provider configured"
    digits = "".join(ch for ch in phone if ch.isdigit())[-10:]
    prefix = "whatsapp:" if channel == "whatsapp" else ""
    sender = settings.twilio_whatsapp_from if channel == "whatsapp" else settings.twilio_sms_from
    try:
        r = httpx.post(f"{settings.twilio_api_base}/2010-04-01/Accounts/{settings.twilio_account_sid}/Messages.json",
                       auth=(settings.twilio_account_sid, settings.twilio_auth_token), timeout=8,
                       data={"From": prefix + sender.removeprefix("whatsapp:"), "To": f"{prefix}+91{digits}", "Body": body})
        return f"twilio-{channel}", *(("SENT", None) if r.status_code in (200, 201) else ("FAILED", f"HTTP {r.status_code}"))
    except httpx.HTTPError as e:
        return f"twilio-{channel}", "FAILED", type(e).__name__
