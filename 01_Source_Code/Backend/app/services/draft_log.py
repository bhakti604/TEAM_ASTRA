"""The history of a complaint before it has a number: saved, continued, sent, sent again, reminded.

Only what happened and when. The citizen's words stay in the draft (deleted after 30 days) or in the filed complaint.
Callers commit; a repeated event right after the same one is counted on the same line."""
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.models import DraftEvent
from app.utils import iso, utcnow

TEXT = {"DRAFT_SAVED": "Draft saved", "DRAFT_EDITED": "The citizen changed the draft", "DRAFT_RESUMED": "The citizen continued the draft", "NOT_COMPLETE": "Sent, but something was missing: asked again",
        "SUBMITTED": "Sent and registered", "RETRY": "The same complaint was sent again: the same number was returned", "RECOVERED": "Finished after an interruption",
        "DRAFT_REMINDER": "Reminder: this complaint is not sent yet", "DRAFT_FLAGGED": "Urgent draft not sent: an officer was told", "DISCARDED": "The citizen discarded the draft"}


def log(db: Session, draft_id: str, kind: str, note: str = "", *, gid: str | None = None, at: datetime | None = None) -> None:
    at = at or utcnow()
    db.flush()
    last = db.scalar(select(DraftEvent).where(DraftEvent.draft_id == draft_id).order_by(DraftEvent.id.desc()).limit(1))
    if last is not None and last.kind == kind:
        last.times, last.last_at = last.times + 1, at
        last.note = note or last.note
    else:
        db.add(DraftEvent(draft_id=draft_id, grievance_id=gid or (last.grievance_id if last else None), kind=kind, note=note[:200], at=at, last_at=at))
    if gid:
        db.flush()
        db.execute(update(DraftEvent).where(DraftEvent.draft_id == draft_id).values(grievance_id=gid))


def history(db: Session, *, gid: str | None = None, draft_id: str | None = None) -> list[dict]:
    q = select(DraftEvent).where(DraftEvent.grievance_id == gid if gid else DraftEvent.draft_id == draft_id).order_by(DraftEvent.id)
    return [{"at": iso(e.at), "last_at": iso(e.last_at), "kind": e.kind, "times": e.times,
             "text": TEXT.get(e.kind, e.kind) + (f" ({e.times} times)" if e.times > 1 else "") + (f". {e.note}" if e.note else "")} for e in db.scalars(q)]
