"""Repeat-complaint notice: before a citizen files, tell them if the same problem is already being handled at the same place
("Known incident INC-0007, Sanitation Department, expected by ...").

Uses the Duplicate agent's comparison (services/similarity.py), without a category because the draft has not been classified yet.
The citizen can still file: nothing is blocked. Or they add what they know (`Support`) and follow the progress.

Privacy: never reveals another citizen's text, ID or contact; sensitive / identity-hiding cases are never shown at all.
"""
from datetime import timedelta

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.duplicate import meaning_score
from app.config import settings
from app.db.models import Category, Department, Grievance
from app.services import similarity
from app.services.embeddings import embed_one
from app.services.lifecycle import OPEN_STATUSES
from app.services.messages import status_label
from app.services.privacy import is_protected
from app.utils import utcnow


def find_match(db: Session, *, description_en: str, taluka: str | None, locality: str | None, text: str | None = None,
               landmark: str | None = None) -> tuple[Grievance, similarity.Verdict] | None:
    """The open complaint that describes the same problem at the same place, if there is one."""
    if not taluka or not description_en:
        return None
    try:
        vec = embed_one(description_en)
    except Exception:
        return None  # the notice is a convenience; never block intake on it
    now = utcnow()
    me = similarity.read("", f"{text or description_en}{f'. Near {landmark}' if landmark else ''}", taluka=taluka, locality=locality, at=now)
    cats = {c.category_id: c for c in db.scalars(select(Category))}
    best = None
    for g in db.scalars(select(Grievance).where(Grievance.taluka == taluka, Grievance.created_at >= now - timedelta(hours=settings.dup_window_hours),
                                                Grievance.status.in_(OPEN_STATUSES), Grievance.embedding.is_not(None))):
        cat = cats.get(g.category_id)
        if cat is None or is_protected(g, cat):
            continue
        other = np.asarray(g.embedding, dtype=np.float32)
        if other.shape != vec.shape:
            continue
        v = similarity.compare(me, similarity.facts(g), meaning_score(float(np.dot(vec, other))))
        # a different or unknown place is not "already reported"
        if v.level == similarity.HIGH and (best is None or v.score > best[1].score):
            best = g, v
    return best


def view(db: Session, g: Grievance, lang: str | None) -> dict:
    """What anybody may know about a reported problem: no words, no ID, no person."""
    dept, cat = db.get(Department, g.assigned_dept) if g.assigned_dept else None, db.get(Category, g.category_id)
    return {"incident_id": g.incident_id, "category": cat.subcategory if cat else None, "status": g.status, "status_label": status_label(g.status, lang),
            "department": dept.department_name if dept else None, "expected_by": g.due_at.date().isoformat() if g.due_at else None}


def find_known_issue(db: Session, *, lang: str | None, **what) -> dict | None:
    if not (found := find_match(db, **what)):
        return None
    return {**view(db, found[0], lang), "score": found[1].score, "can_still_file": True}
