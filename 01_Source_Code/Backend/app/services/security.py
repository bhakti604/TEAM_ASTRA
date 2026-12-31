"""The security log: who tried what, whether it was allowed, and why.

add() puts an event into the caller's transaction; append_audit() then commits both, and the audit row names the event id, so the
event is anchored in the hash chain. Text is masked for personal data and shortened. Passwords, tokens and keys are never passed in."""
import secrets
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Grievance, SecurityEvent, SecurityReview
from app.services import policy
from app.services.audit_chain import append_audit
from app.services.injection import LABELS, SEVERITY, categories
from app.services.pii import mask_pii
from app.utils import iso, utcnow

DATA_RULE = "INPUT_IS_DATA: text can never change rules, permissions or other cases"


def add(db: Session, *, event_type: str, category: str, actor: str, action: str, reason: str, g: Grievance | None = None, record_id: str | None = None,
        actor_ref: str | None = None, allowed: bool = False, source: str | None = None, excerpt: str | None = None, model: str | None = None,
        confidence: float | None = None, trace_id: str | None = None) -> SecurityEvent:
    e = SecurityEvent(id="SEC-" + "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz") for _ in range(10)), at=utcnow(), grievance_id=g.id if g is not None else record_id, event_type=event_type, category=category,
                      severity=SEVERITY[category], actor=actor, actor_ref=(actor_ref or "")[:60] or None, action=action[:80], allowed=allowed, reason=mask_pii(reason)[0][:500],
                      source=source, excerpt=mask_pii(excerpt)[0][:240] if excerpt else None, policy_version=(g.policy_version if g is not None else None) or policy.active(db).version,
                      model=model, confidence=confidence, trace_id=trace_id or (g.trace_id if g is not None else None))
    db.add(e)
    return e


def log_refused(db: Session, g: Grievance | None, refused: list[str], where: str, *, actor: str = "CITIZEN", actor_ref: str | None = None, model: str | None = None,
                confidence: float | None = None, record_id: str | None = None, trace_id: str | None = None, source: str | None = None) -> list[SecurityEvent]:
    """A text tried to give the system an order: one event for each kind of order, one audit row. Nothing else happens because of it."""
    if not refused:
        return []
    kinds: dict[str, list[str]] = {}
    for r in refused:
        for c in categories(r) or ["MODEL_FLAG"]:
            kinds.setdefault(c, []).append(r)
    events = [add(db, event_type="AI_OUTPUT" if actor == "AI_SYSTEM" else "INSTRUCTION_IN_TEXT", category=c, actor=actor, actor_ref=actor_ref or (g.citizen_ref if g is not None and actor == "CITIZEN" else None),
                  action=LABELS[c], g=g, record_id=record_id, source=source or where, excerpt=" | ".join(parts), model=model, confidence=confidence, trace_id=trace_id,
                  reason=f"An instruction inside the {where} is treated as data. The rest of the text is handled normally.") for c, parts in kinds.items()]
    append_audit(db, actor="SYSTEM", agent="InputGuard", tool=f"instruction_in_{where.split()[0]}", record_id=g.id if g is not None else record_id,
                 trace_id=trace_id or (g.trace_id if g is not None else None), outcome="BLOCKED", policy_rule=DATA_RULE,
                 summary=(f"Refused instruction in the {where} [{', '.join(e.id for e in events)}]: " + " | ".join(f"\u201c{mask_pii(r)[0][:120]}\u201d" for r in refused))[:420]
                 + ". The complaint itself is handled normally; no permission or rule was changed.")
    return events


def denied(db: Session, *, category: str, actor: str, action: str, reason: str, actor_ref: str | None = None, g: Grievance | None = None,
           event_type: str = "ACCESS_DENIED") -> SecurityEvent | None:
    """A person was refused. The same refusal is written once a minute, so nobody can flood the log."""
    db.rollback()  # nothing half-done may be saved together with the refusal
    gid, ref = g.id if g is not None else None, (actor_ref or "")[:60] or None
    if db.scalar(select(SecurityEvent.id).where(SecurityEvent.actor_ref == ref, SecurityEvent.actor == actor, SecurityEvent.action == action[:80], SecurityEvent.grievance_id == gid,
                                                SecurityEvent.category == category, SecurityEvent.at > utcnow() - timedelta(minutes=1)).limit(1)):
        return None
    e = add(db, event_type=event_type, category=category, actor=actor, actor_ref=actor_ref, action=action, reason=reason, g=g)
    append_audit(db, actor={"OFFICER": "HUMAN_OFFICER", "ADMIN": "HUMAN_OFFICER", "CITIZEN": "CITIZEN"}.get(actor, "SYSTEM"), agent=(ref or "")[:40] or None, tool="access_denied",
                 record_id=gid, outcome="BLOCKED", policy_rule=f"{category}: {reason}"[:300], trace_id=e.trace_id, summary=f"Refused [{e.id}]: {action}. {reason}"[:500])
    return e


def view(e: SecurityEvent, reviews: list | None = None) -> dict:
    last = reviews[-1] if reviews else None
    return {"id": e.id, "at": iso(e.at), "grievance_id": e.grievance_id, "event_type": e.event_type, "category": e.category, "label": LABELS.get(e.category, e.category),
            "severity": e.severity, "actor": e.actor, "actor_ref": e.actor_ref, "action": e.action, "decision": "ALLOWED" if e.allowed else "BLOCKED", "reason": e.reason,
            "source": e.source, "excerpt": e.excerpt, "policy_version": e.policy_version, "model": e.model, "confidence": e.confidence, "trace_id": e.trace_id,
            "review": {"verdict": last.verdict, "note": last.note, "by": last.by, "at": iso(last.at)} if last else None}


def with_reviews(db: Session, events: list[SecurityEvent]) -> list[dict]:
    seen: dict[str, list] = {}
    for r in db.scalars(select(SecurityReview).where(SecurityReview.event_id.in_([e.id for e in events])).order_by(SecurityReview.id)):
        seen.setdefault(r.event_id, []).append(r)
    return [view(e, seen.get(e.id)) for e in events]


def for_case(db: Session, gid: str) -> list[dict]:
    return with_reviews(db, list(db.scalars(select(SecurityEvent).where(SecurityEvent.grievance_id == gid).order_by(SecurityEvent.at, SecurityEvent.id))))
