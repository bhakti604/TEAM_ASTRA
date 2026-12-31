"""The security log for officers: what was tried, what was blocked and why. Read-only apart from adding a review.

Administrators see everything. An officer sees only events of the cases they may open. Citizens and strangers get 401."""
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.auth import require_officer
from app.db.models import Grievance, SecurityEvent, SecurityReview
from app.db.session import get_db
from app.services import security
from app.services.access import lead_scope, Who
from app.services.audit_chain import append_audit
from app.services.clean_json import CleanJSON
from app.services.pii import mask_pii
from app.utils import utcnow

router = APIRouter(prefix="/api/security", tags=["security"], dependencies=[Depends(require_officer)], default_response_class=CleanJSON)


def _visible(who: Who) -> list:
    return [] if who.is_admin else [SecurityEvent.grievance_id.in_(select(Grievance.id).where(*lead_scope(who)))]


@router.get("/events")
def events(severity: Literal["medium", "high", "critical"] | None = None, event_type: str | None = None, category: str | None = None, grievance_id: str | None = None,
           unreviewed: bool = False, limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0), db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    q = select(SecurityEvent).where(*_visible(who))
    for column, value in ((SecurityEvent.severity, severity), (SecurityEvent.event_type, event_type), (SecurityEvent.category, category), (SecurityEvent.grievance_id, grievance_id)):
        if value:
            q = q.where(column == value)
    if unreviewed:
        q = q.where(SecurityEvent.id.not_in(select(SecurityReview.event_id)))
    return security.with_reviews(db, list(db.scalars(q.order_by(SecurityEvent.at.desc(), SecurityEvent.id).limit(limit).offset(offset))))


@router.get("/summary")
def summary(days: int = Query(30, ge=1, le=365), db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    where = [*_visible(who), SecurityEvent.at >= utcnow() - timedelta(days=days)]

    def by(column):
        return dict(db.execute(select(column, func.count()).where(*where).group_by(column)).all())

    return {"days": days, "total": db.scalar(select(func.count()).select_from(SecurityEvent).where(*where)), "by_severity": by(SecurityEvent.severity),
            "by_type": by(SecurityEvent.event_type), "by_category": by(SecurityEvent.category),
            "unreviewed": db.scalar(select(func.count()).select_from(SecurityEvent).where(*where, SecurityEvent.id.not_in(select(SecurityReview.event_id))))}


class ReviewIn(BaseModel):
    verdict: Literal["CONFIRMED", "FALSE_ALARM"]
    note: str | None = Field(default=None, max_length=300)


@router.post("/events/{event_id}/review", status_code=201)
def review(event_id: str, body: ReviewIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """The event itself never changes. The opinion is added next to it, with the officer's name from the session."""
    e = db.scalar(select(SecurityEvent).where(SecurityEvent.id == event_id, *_visible(who)))
    if e is None:
        raise HTTPException(404, "No such event")
    note = mask_pii(body.note.strip())[0] if body.note and body.note.strip() else None
    db.add(SecurityReview(event_id=e.id, verdict=body.verdict, note=note, by=who.username))
    append_audit(db, actor="HUMAN_OFFICER", agent=who.username[:40], tool="review_security_event", record_id=e.grievance_id, trace_id=e.trace_id,
                 summary=f"{e.id} reviewed: {body.verdict}" + (f". {note}" if note else ""))
    return security.with_reviews(db, [e])[0]
