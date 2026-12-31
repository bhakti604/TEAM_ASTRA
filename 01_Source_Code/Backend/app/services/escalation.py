"""Missed deadlines and disputes move a case one level up, under the SAME complaint number:

    level 0 duty officer -> level 1 supervisor -> level 2 senior officer -> (missed again) human intervention flag

- The next deadline comes from the active policy: escalation_hours "supervisor|senior", 24|12 before V4 states them.
- Every trigger has a unique key (this deadline, this dispute), so running the job twice changes nothing.
- The filing date, the original deadline, every earlier deadline and every reason stay in the case_events timeline.
- The case change and its event are committed together; webhooks and messages follow from the outbox (run_effects)."""
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import Alert, CaseEvent, Department, Grievance, Officer
from app.services import policy
from app.services.audit_chain import append_audit
from app.services.lifecycle import OPEN_STATUSES
from app.services.policy_pack import DEFAULT_ESCALATION
from app.utils import iso, utcnow

LEVELS = ("Duty officer", "Supervisor", "Senior officer")


def current_deadline(g: Grievance) -> datetime | None:
    return g.escalation_due_at or g.due_at


def owner_for(db: Session, g: Grievance, level: int) -> tuple[str | None, str, str]:
    """(username or None, name shown, department that is alerted) for a level."""
    dept_id = settings.escalation_department_id if level == 2 else (g.assigned_dept or g.policy_dept or settings.escalation_department_id)
    want = {0: "DUTY", 1: "SUPERVISOR", 2: "SENIOR"}[level]
    if o := find_officer(db, dept_id, want, g.taluka):
        return o.username, o.name, dept_id
    dept = db.get(Department, dept_id)
    return None, f"{dept.department_name if dept else dept_id} - {('Duty Officer', 'Supervisor', 'Senior Officer')[level]} (Demo)", dept_id


def find_officer(db: Session, dept_id: str, level: str, taluka: str | None) -> Officer | None:
    """The first active account of this department and level that covers the taluka."""
    for o in db.scalars(select(Officer).where(Officer.department_id == dept_id, Officer.active.is_(True), Officer.level == level).order_by(Officer.id)):
        if not o.talukas or not taluka or taluka in o.talukas:
            return o
    return None


def advance(db: Session, g: Grievance, *, trigger: str, reason: str, now: datetime | None = None) -> CaseEvent | None:
    """Process one trigger once. Returns the new event, or None when this trigger was already processed."""
    now = now or utcnow()
    level, previous = g.escalation_level or 0, current_deadline(g)
    key = f"escalation:{g.id}:{trigger}"
    base = {"trigger": trigger.split(":")[0], "reason": reason, "from_level": level, "previous_deadline": iso(previous), "previous_owner": g.assignee,
            "original_deadline": iso(g.due_at), "filed_at": iso(g.created_at), "age_days": round((now - g.created_at).total_seconds() / 86400, 1)}
    try:
        if level >= 2:
            ev = policy.add_event(db, g, "INTERVENTION", key, f"{reason}. Already with the senior officer: a person must step in now", base, at=now, effects=True)
            if ev:
                g.needs_intervention = True
        else:
            eff = policy.effective_for(db, g)
            hours = (eff.escalation_hours if eff else DEFAULT_ESCALATION)[level]
            username, name, dept_id = owner_for(db, g, level + 1)
            due = now + timedelta(hours=hours)
            ev = policy.add_event(db, g, "ESCALATION", key, f"{reason}. {LEVELS[level]} -> {LEVELS[level + 1]} ({name}), new deadline in {hours} hours",
                                  {**base, "to_level": level + 1, "new_owner": name, "owner_department": dept_id, "next_deadline": iso(due), "hours": hours},
                                  at=now, effects=True)
            if ev:
                g.escalation_level, g.escalation_due_at = level + 1, due
                g.assignee, g.assigned_officer = name, username
        db.commit()
    except IntegrityError:  # another process handled the same trigger a moment ago
        db.rollback()
        return None
    return ev


def check_deadline(db: Session, g: Grievance, now: datetime) -> CaseEvent | None:
    due = current_deadline(g)
    if g.status not in OPEN_STATUSES or due is None or now < due:
        return None
    level = g.escalation_level or 0
    return advance(db, g, trigger=f"deadline:{level}:{iso(due)}", reason=f"{LEVELS[level]} missed the deadline {due:%d %b %Y %H:%M} UTC", now=now)


def run_effects(db: Session) -> int:
    from app.services.actions import Actor, alert_department
    from app.services.notify import notify_citizen

    n = 0
    for ev in list(db.scalars(select(CaseEvent).where(CaseEvent.kind.in_(["ESCALATION", "INTERVENTION"]), CaseEvent.effects_done.is_(False)).order_by(CaseEvent.id))):
        g, d = db.get(Grievance, ev.grievance_id), ev.data
        ev.effects_done = True
        top = ev.kind == "INTERVENTION"
        text = f"{g.id}: {ev.message}. Filed {d['filed_at'][:10]}, open for {d['age_days']} days."
        db.add(Alert(type="HUMAN_INTERVENTION" if top else "ESCALATED", grievance_id=g.id, message=text, key=f"EV:{ev.id}", explanation=d))
        append_audit(db, actor="SYSTEM", agent="EscalationEngine", tool="escalate_level", record_id=g.id, trace_id=g.trace_id,
                     policy_rule=f"POLICY_{g.policy_version or 'V1'}: supervisor and senior hours", summary=text[:500])
        alert_department(db, g, settings.escalation_department_id if top else d["owner_department"], "HUMAN_INTERVENTION" if top else "ESCALATED_TO_YOU",
                         Actor(actor="SYSTEM", agent="EscalationEngine", trace_id=g.trace_id, reason=d["reason"]), text,
                         extra={"level": d.get("to_level", 2), "owner": d.get("new_owner"), "next_deadline": d.get("next_deadline")})
        if not top:
            notify_citizen(db, g, "escalated", next=d["next_deadline"][:16].replace("T", " ") + " UTC")
        n += 1
    return n


def take_over(db: Session, g: Grievance, by: str, note: str, hours: int, now: datetime | None = None) -> CaseEvent:
    """A person of the coordination cell takes responsibility and commits to a new deadline."""
    now = now or utcnow()
    previous, due = current_deadline(g), now + timedelta(hours=hours)
    ev = policy.add_event(db, g, "TAKEN_OVER", f"takeover:{g.id}:{iso(now)}", f"{by} took responsibility: {note}. New deadline in {hours} hours",
                          {"previous_deadline": iso(previous), "next_deadline": iso(due), "new_owner": by, "reason": note, "original_deadline": iso(g.due_at)}, at=now)
    g.needs_intervention, g.escalation_level, g.escalation_due_at, g.assignee = False, 2, due, by
    append_audit(db, actor="HUMAN_OFFICER", agent=by, tool="take_over_case", record_id=g.id, trace_id=g.trace_id, summary=ev.message[:500])
    return ev
