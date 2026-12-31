"""Silence is not consent. This job reminds citizens who have not answered, and tells an officer when a case is stuck.
It never closes, confirms or rejects anything.

  questions not answered   reminder after 24 h, a person takes over after 48 h (urgent cases: 2 h and 4 h)
  fix not confirmed        reminder after 3 days, an officer is asked to call after 7 days; the case stays RESOLVED
  unfinished draft         marked with a reminder in the app after 24 h; an urgent one is flagged to a person after 1 h
Every reminder has a unique key, so repeated runs send nothing twice."""
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import Alert, AnonymousAccess, CaseEvent, Grievance, SavedDraft
from app.config import settings
from app.services import draft_log, policy
from app.services.actions import Actor, alert_department
from app.services.audit_chain import append_audit
from app.services.lifecycle import OPEN_STATUSES, can_transition, change_status
from app.services.notify import notify_citizen
from app.utils import iso, utcnow

DRAFT_DAYS = 30


def _asked_at(db: Session, g: Grievance) -> datetime:
    """When the citizen last heard from us about these questions (an answer to some of them starts a new wait)."""
    times = [e.at for e in db.scalars(select(CaseEvent).where(CaseEvent.grievance_id == g.id, CaseEvent.kind.in_(["POLICY", "ANSWERS"])))
             if e.kind == "ANSWERS" or e.data.get("asked")]
    return max(times, default=g.created_at)


def _once(db: Session, g: Grievance, kind: str, key: str, message: str, now: datetime) -> bool:
    return policy.add_event(db, g, kind, key, message, at=now) is not None


def _flag(db: Session, g: Grievance, key: str, message: str, now: datetime) -> bool:
    if not _once(db, g, "NO_REPLY", key, message, now):
        return False
    db.add(Alert(type="NO_REPLY", grievance_id=g.id, message=message, key=key[:80]))
    append_audit(db, actor="SYSTEM", agent="Reminders", tool="flag_no_reply", record_id=g.id, trace_id=g.trace_id,
                 policy_rule="SILENCE_IS_NOT_CONSENT", summary=message)
    return True


def run(db: Session, now: datetime | None = None, only: str | None = None) -> dict:
    from app.agents.action import is_urgent
    from app.services.privacy import is_protected

    now = now or utcnow()
    out = {"reminders": 0, "flagged": 0, "drafts_flagged": 0, "draft_reminders": 0}
    mine = [Grievance.id == only] if only else []
    for g in list(db.scalars(select(Grievance).where(Grievance.status.in_(OPEN_STATUSES), *mine))):
        if not g.pending_fields:
            continue
        asked = _asked_at(db, g)
        urgent = is_urgent(db, g) or is_protected(g, None)
        remind, flag = (2, 4) if urgent else (24, 48)
        waited = now - asked
        if waited >= timedelta(hours=remind) and _once(db, g, "REMINDER", f"remind:answers:{g.id}:{iso(asked)}", "Reminder sent: the questions are still open", now):
            notify_citizen(db, g, "reminder_answers")
            out["reminders"] += 1
        if waited >= timedelta(hours=flag) and _flag(db, g, f"noreply:answers:{g.id}:{iso(asked)}",
                                                     f"{g.id}: {'URGENT, ' if urgent else ''}no answer from the citizen for {flag} hours. Please call, or continue without the answers.", now):
            if g.gate_decision == "AUTO_ROUTE":  # the held work order now needs a person's decision
                g.gate_decision, g.gate_rule = "HUMAN_REVIEW", "R13_NO_REPLY"
                g.gate_reason = f"The citizen has not answered for {flag} hours; an officer decides how to continue."
                if can_transition(g.status, "IN_REVIEW"):
                    change_status(db, g, "IN_REVIEW", "SYSTEM", note=g.gate_reason)
            if urgent:  # an urgent case does not wait for someone to look at the list
                alert_department(db, g, settings.escalation_department_id, "URGENT_NO_REPLY", Actor(actor="SYSTEM", agent="Reminders", trace_id=g.trace_id, reason="No reply to an urgent case"),
                                 f"{g.id}: urgent, and the citizen has not answered for {flag} hours. A person must call or continue without the answers.")
            out["flagged"] += 1
    for g in list(db.scalars(select(Grievance).where(Grievance.status == "RESOLVED", Grievance.resolved_at.is_not(None), *mine))):
        waited, stamp = now - g.resolved_at, iso(g.resolved_at)
        if waited >= timedelta(days=3) and _once(db, g, "REMINDER", f"remind:confirm:{g.id}:{stamp}", "Reminder sent: is it really fixed?", now):
            notify_citizen(db, g, "reminder_confirm")
            out["reminders"] += 1
        if waited >= timedelta(days=7) and _flag(db, g, f"noreply:confirm:{g.id}:{stamp}",
                                                 f"{g.id}: the citizen has not said whether it is fixed (7 days). It stays unconfirmed; please call or visit.", now):
            out["flagged"] += 1
    if not only:
        for d in list(db.scalars(select(SavedDraft).where(SavedDraft.grievance_id.is_(None), SavedDraft.urgent.is_(True), SavedDraft.owner_key.is_(None),  # a private draft is nobody else's business until it is sent
                                                          SavedDraft.flagged_at.is_(None),
                                                          SavedDraft.updated_at <= now - timedelta(hours=1)))):
            d.flagged_at = now
            draft_log.log(db, d.id, "DRAFT_FLAGGED", at=now)
            db.add(Alert(type="DRAFT_UNFINISHED", key=f"DRAFT:{d.id}", message=f"{d.id}: an urgent complaint ({d.data['draft'].get('taluka') or 'place unknown'}) was started "
                                                                               "but not submitted. The app shows the citizen how to finish it."))
            out["drafts_flagged"] += 1
        for d in list(db.scalars(select(SavedDraft).where(SavedDraft.grievance_id.is_(None), SavedDraft.reminded_at.is_(None), SavedDraft.updated_at <= now - timedelta(hours=24),
                                                          SavedDraft.updated_at >= now - timedelta(days=DRAFT_DAYS)))):
            d.reminded_at = now  # the app shows it at the top until the citizen continues or removes it
            draft_log.log(db, d.id, "DRAFT_REMINDER", at=now)
            out["draft_reminders"] += 1
        for d in list(db.scalars(select(SavedDraft).where(SavedDraft.updated_at < now - timedelta(days=DRAFT_DAYS)))):
            db.delete(d)  # personal text is not kept longer than needed; a filed complaint keeps its own record
        # An anonymous draft that was not sent disappears after a day, and so does a private code that was never used.
        old = now - timedelta(hours=24)
        codes = select(AnonymousAccess.verifier).where(AnonymousAccess.grievance_id.is_(None))
        db.execute(delete(SavedDraft).where(SavedDraft.owner_key.in_(codes), SavedDraft.updated_at < old))
        db.flush()
        db.execute(delete(AnonymousAccess).where(AnonymousAccess.grievance_id.is_(None), AnonymousAccess.created_at < old,
                                                 AnonymousAccess.verifier.not_in(select(SavedDraft.owner_key).where(SavedDraft.owner_key.is_not(None)))))
    db.commit()
    return out
