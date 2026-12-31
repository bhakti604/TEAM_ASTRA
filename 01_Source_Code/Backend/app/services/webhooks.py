"""Department webhooks.

Every delivery is stored in webhook_events. If a URL is configured for the department it is really POSTed:
  WEBHOOK_URLS={"D003": "https://..."}            one URL per department, and / or
  WEBHOOK_URL=https://example.org/hook/{department_id}    a default for the others
Otherwise the event is marked SIMULATED and nobody is told it was delivered.

Each POST carries X-Pratisaad-Event-Id (so receivers can ignore repeats) and, with WEBHOOK_SECRET set,
X-Pratisaad-Signature = "sha256=" + HMAC of the body. A failure never breaks the case: the event is kept as
FAILED, an alert is raised, and the SLA watcher job retries it. URLs come only from server settings.
"""
import hashlib
import hmac
import json
import logging

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import Alert, Department, WebhookEvent
from app.utils import iso, utcnow

log = logging.getLogger("pratisaad.webhooks")
MAX_ATTEMPTS = 6


class UnknownWebhook(LookupError):
    pass


def url_for(department_id: str) -> str | None:
    url = settings.webhook_urls.get(department_id) or settings.webhook_url
    return url.replace("{department_id}", department_id) if url else None


def _post(event: WebhookEvent, url: str) -> None:
    body = json.dumps({"event_id": event.id, "sent_at": iso(utcnow()), "webhook_id": event.webhook_id, **event.payload},
                      ensure_ascii=False, default=str).encode()
    headers = {"Content-Type": "application/json", "User-Agent": "pratisaad-webhook/1", "X-Pratisaad-Event-Id": str(event.id)}
    if settings.webhook_secret:
        headers["X-Pratisaad-Signature"] = "sha256=" + hmac.new(settings.webhook_secret.encode(), body, hashlib.sha256).hexdigest()
    event.attempts = (event.attempts or 0) + 1
    try:
        r = httpx.post(url, content=body, headers=headers, timeout=settings.webhook_timeout_s, follow_redirects=False)
        event.http_status = r.status_code
        ok = 200 <= r.status_code < 300
        event.status, event.error = ("DELIVERED", None) if ok else ("FAILED", f"HTTP {r.status_code}")
    except httpx.HTTPError as e:
        event.http_status, event.status, event.error = None, "FAILED", type(e).__name__  # no URL in the message


def _alert(db: Session, event: WebhookEvent, dept_id: str) -> None:
    key = f"WEBHOOK_FAILED:{event.id}"
    if db.scalar(select(Alert.id).where(Alert.key == key)) is None:
        db.add(Alert(type="WEBHOOK_FAILED", grievance_id=event.payload.get("grievance_id"), key=key,
                     message=f"{dept_id} did not receive '{event.payload.get('event', 'event')}' ({event.error}). It will be retried."))


def deliver(db: Session, webhook_id: str, payload: dict) -> dict:
    dept_id = db.scalar(select(Department.department_id).where(Department.mock_webhook_id == webhook_id))
    if not dept_id:
        raise UnknownWebhook(webhook_id)
    url = url_for(dept_id)
    event = WebhookEvent(webhook_id=webhook_id, payload=payload, status="PENDING" if url else "SIMULATED", attempts=0)
    db.add(event)
    if url:
        db.commit()  # never hold the database lock while waiting for another server
        _post(event, url)
        if event.status == "FAILED":
            _alert(db, event, dept_id)
    db.flush()
    return {"received": event.status in ("DELIVERED", "SIMULATED"), "delivery": event.status, "webhook_id": webhook_id,
            "event_id": event.id, "http_status": event.http_status, "department_id": dept_id}


def retry_failed(db: Session, limit: int = 20) -> dict:
    """Send FAILED (or interrupted) events again, oldest first."""
    q = select(WebhookEvent).where(WebhookEvent.status.in_(["FAILED", "PENDING"]), WebhookEvent.attempts < MAX_ATTEMPTS)
    done = {"retried": 0, "delivered": 0}
    for e in list(db.scalars(q.order_by(WebhookEvent.id).limit(limit))):
        dept_id = db.scalar(select(Department.department_id).where(Department.mock_webhook_id == e.webhook_id))
        url = url_for(dept_id) if dept_id else None
        if not url:
            continue
        _post(e, url)
        db.commit()
        done["retried"] += 1
        done["delivered"] += e.status == "DELIVERED"
    return done
