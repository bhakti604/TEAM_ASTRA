"""One-time codes by SMS (or WhatsApp). Only offered when a real provider is configured; a code is never logged,
returned by the API, or sent through a simulated channel."""
import secrets
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.models import PhoneCode
from app.services import providers
from app.services.passwords import hash_password, verify_password
from app.utils import utcnow

TTL = timedelta(minutes=10)
MAX_ATTEMPTS = 5


def _channel() -> str | None:
    return next((c for c in ("sms", "whatsapp") if providers.twilio_configured(c)), None)


def available() -> bool:
    return _channel() is not None


def send(db: Session, phone: str, purpose: str) -> bool:
    code = f"{secrets.randbelow(10 ** 6):06d}"
    db.execute(update(PhoneCode).where(PhoneCode.phone == phone, PhoneCode.purpose == purpose).values(used=True))
    db.add(PhoneCode(phone=phone, purpose=purpose, code_hash=hash_password(code), expires_at=utcnow() + TTL))
    db.commit()
    _, status, _ = providers.send_twilio(_channel() or "sms", phone, f"PRATISAAD code: {code}. Valid for 10 minutes. Never share it.")
    return status == "SENT"


def check(db: Session, phone: str, purpose: str, code: str) -> bool:
    row = db.scalar(select(PhoneCode).where(PhoneCode.phone == phone, PhoneCode.purpose == purpose, PhoneCode.used.is_(False))
                    .order_by(PhoneCode.id.desc()).limit(1))
    if row is None or row.expires_at < utcnow() or row.attempts >= MAX_ATTEMPTS:
        return False
    row.attempts += 1
    ok = verify_password(code, row.code_hash)
    row.used = ok
    db.commit()
    return ok
