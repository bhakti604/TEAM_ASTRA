"""The action layer: every state-changing action on a grievance goes through here, whether it
comes from an officer via the API or from an agent. So the safety guards live in ONE place
and an agent cannot route around them by calling the database directly.

Guards, in services/authorize.py (raise PolicyBlocked -> HTTP 403, a BLOCKED audit row and a security event):
  API_GUARD_SENSITIVE    AI may not resolve a sensitive / identity-hiding / no-auto category
  API_GUARD_HUMAN_QUEUE  AI may not assign, work-order or resolve a case the gate sent to a human
  API_GUARD_DEPARTMENT   AI may only use the department the active policy names
  API_GUARD_ACTION       AI may not do anything that is not on its short list (close, reopen, re-classify, ...)
Lifecycle rules (raise ActionError -> HTTP 409/422):
  only the citizen closes (confirm) or reopens (dispute) a case.
"""
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.policy_gate import ai_may_resolve
from app.config import settings
from app.db.models import Alert, Category, Department, Grievance, Officer, OfficerCorrection, WorkOrder
from app.db.session import begin_write
from app.services import closure, policy
from app.services.clean_json import mask_text
from app.services.audit_chain import append_audit
from app.services.authorize import PolicyBlocked, authorize  # noqa: F401  (PolicyBlocked is part of this module's interface)
from app.services.jurisdiction import jurisdiction_problem
from app.services.lifecycle import OPEN_STATUSES, InvalidTransition, can_transition, change_status
from app.services.notify import notify_citizen
from app.services.privacy import hides_place, text_for_officers, topics_of
from app.services.pii import mask_pii
from app.services.security import log_refused
from app.services.tracing import observe
from app.services.untrusted import split_instructions
from app.services.webhooks import deliver
from app.utils import iso, utcnow


@dataclass
class Actor:
    actor: str                       # AI_SYSTEM / HUMAN_OFFICER / SYSTEM / CITIZEN
    agent: str | None = None
    model: str | None = None
    confidence: float | None = None
    reason: str | None = None
    trace_id: str | None = None
    officer_id: str | None = None

    def audit(self) -> dict:
        return {"actor": self.actor, "agent": self.agent or self.officer_id, "model": self.model,
                "confidence": self.confidence, "trace_id": self.trace_id}


class ActionError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code, self.message = status_code, message


def _gate_rule(g: Grievance) -> str | None:
    return f"{g.gate_rule}: {g.gate_reason}" if g.gate_rule else None


def _cat(db: Session, g: Grievance) -> Category | None:
    return db.get(Category, g.category_id) if g.category_id else None


# ---------- officer / agent actions ----------

def assign_department(db: Session, g: Grievance, department_id: str, actor: Actor, *,
                      officer_username: str | None = None, notify: bool = True) -> Department:
    dept = db.get(Department, department_id)
    if not dept:
        raise ActionError(422, f"Unknown department_id {department_id}")
    authorize(db, "assign_department", actor, g, department_id=dept.department_id)
    if problem := jurisdiction_problem(dept, g.taluka):
        raise ActionError(422, problem)
    officer = None
    if officer_username:
        officer = db.scalar(select(Officer).where(Officer.username == officer_username.lower(), Officer.active.is_(True)))
        if officer is None:
            raise ActionError(422, f"No active officer '{officer_username}'")
        if officer.department_id != dept.department_id:
            raise ActionError(422, f"{officer.name} does not work in {dept.department_name}")
        if officer.talukas and g.taluka and g.taluka not in officer.talukas:
            raise ActionError(422, f"{officer.name} does not cover {g.taluka} taluka")
    if g.status == "CLOSED":
        raise ActionError(409, f"{g.id} is closed")
    cat = _cat(db, g)
    g.assigned_dept = dept.department_id
    g.assigned_officer = officer.username if officer else None
    g.assignee = officer.name if officer else (cat.default_assignee if cat and cat.responsible_department_id == dept.department_id
                                               else f"{dept.department_name} - Duty Officer (Demo)")
    if g.status in {"SUBMITTED", "IN_REVIEW", "REOPENED"}:
        change_status(db, g, "ASSIGNED", actor.actor, note=f"Assigned to {dept.department_id}")
    append_audit(db, **actor.audit(), tool="assign_department", record_id=g.id, policy_rule=_gate_rule(g),
                 summary=f"Assigned to {dept.department_id} {dept.department_name}{f' ({officer.username})' if officer else ''}. {actor.reason or ''}".strip())
    if notify:
        notify_citizen(db, g, "assigned")
    return dept


def _next_wo_id(db: Session) -> str:
    begin_write(db)
    last = db.scalar(select(WorkOrder.id).order_by(WorkOrder.id.desc()).limit(1))
    return f"WO-{(int(last.split('-')[1]) + 1) if last else 1:05d}"


def create_work_order(db: Session, g: Grievance, actor: Actor, *, details: str, department_id: str | None = None,
                      draft: dict | None = None, notify: bool = True) -> WorkOrder:
    """Create a work order and fire the department's (mock) webhook."""
    cat = _cat(db, g)
    eff = policy.effective_for(db, g)
    dept_id = department_id or g.assigned_dept or (eff.department_id if eff else None)
    dept = db.get(Department, dept_id) if dept_id else None
    if not dept:
        raise ActionError(422, "No department given and none could be inferred")
    authorize(db, "create_work_order", actor, g, department_id=dept.department_id)

    masked = hides_place(g, cat)
    draft = draft or {}
    details = text_for_officers(g, cat, mask_text(details)) or ""  # this leaves the server
    wo_id = _next_wo_id(db)
    payload = {
        "event": "WORK_ORDER", "work_order_id": wo_id, "grievance_id": g.id, "category_id": g.category_id,
        "subcategory": cat.subcategory if cat else None, "taluka": g.taluka,
        "locality": None if masked else g.locality, "priority_score": g.priority_score,
        "due_at": iso(g.due_at), "title": draft.get("title"), "details": details,
        "checklist": draft.get("checklist"), "estimated_days": draft.get("estimated_days"),
        "issued_by": actor.actor, "policy_version": g.policy_version,
        "answers": None if masked else g.answers,
        "callback": f"/mock-webhooks/{dept.mock_webhook_id}/complete",
    }
    wo = WorkOrder(id=wo_id, grievance_id=g.id, department_id=dept.department_id, webhook_id=dept.mock_webhook_id,
                   payload=payload, title=draft.get("title"), instructions=details,
                   estimated_days=draft.get("estimated_days"), drafted_by=draft.get("drafted_by"))
    db.add(wo)
    with observe("fire_webhook", as_type="tool", input={"webhook_id": dept.mock_webhook_id, "payload": payload}) as obs:
        wo.response = deliver(db, dept.mock_webhook_id, payload)
        obs.update(output=wo.response)
    wo.status = "SENT" if wo.response["received"] else "SEND_FAILED"
    if not g.assigned_dept:
        g.assigned_dept = dept.department_id
    if g.status != "IN_PROGRESS" and can_transition(g.status, "IN_PROGRESS"):
        change_status(db, g, "IN_PROGRESS", actor.actor, note=f"Work order {wo_id} sent to {dept.department_id}")
    append_audit(db, **actor.audit(), tool="create_work_order+fire_webhook", record_id=g.id, policy_rule=_gate_rule(g),
                 summary=f"{wo_id} for {dept.mock_webhook_id} ({dept.department_name}): {wo.response['delivery']}. {actor.reason or ''}".strip())
    if notify:
        notify_citizen(db, g, "work_started", wo=wo_id)
    return wo


def set_status(db: Session, g: Grievance, status: str, actor: Actor, *, note: str | None = None,
               resolution_text: str | None = None, notify: bool = True) -> None:
    authorize(db, "update_status", actor, g, status=status)
    if status == "CLOSED":
        raise ActionError(409, "Only the citizen can close a case: POST /api/grievances/{id}/confirm")
    if status == "REOPENED":
        raise ActionError(409, "Cases are reopened by a citizen dispute: POST /api/grievances/{id}/dispute")

    if status == "RESOLVED" and can_transition(g.status, "RESOLVED"):
        if why := closure.blocker(db, g, resolution_text or note):
            raise ActionError(409, why)
    old = g.status
    try:
        change_status(db, g, status, actor.actor, note=note or actor.reason)
    except InvalidTransition as e:
        db.rollback()
        raise ActionError(409, str(e))
    if status == "RESOLVED":
        g.resolution_text = resolution_text or note
        g.resolution_actor = actor.actor
    append_audit(db, **actor.audit(), tool="update_status", record_id=g.id, policy_rule=_gate_rule(g),
                 summary=f"Status {old} -> {status}. {actor.reason or note or ''}".strip())
    if notify and status == "RESOLVED":
        notify_citizen(db, g, "resolved", resolution=g.resolution_text)


def alert_department(db: Session, g: Grievance, department_id: str, event: str, actor: Actor,
                     message: str, extra: dict | None = None) -> dict:
    """Tell a department's duty officer that something needs a human (not a work order).
    The payload never carries complaint text, and identity-hiding cases carry no locality."""
    authorize(db, "alert_department", actor, g)
    dept = db.get(Department, department_id)
    cat = _cat(db, g)
    masked = hides_place(g, cat)
    lead = g.assigned_dept or g.policy_dept
    secret = bool(lead and lead != department_id and topics_of(g))  # another department does not learn what a personal matter is about
    payload = {"event": event, "grievance_id": g.id, "category_id": None if secret else g.category_id, "taluka": g.taluka,
               "locality": None if masked else g.locality, "priority_score": g.priority_score,
               "due_at": iso(g.due_at), "message": message, "queue_url": f"/officer/grievances/{g.id}", **(extra or {})}
    with observe(f"alert_department:{event}", as_type="tool", input={"department_id": department_id, "payload": payload}) as obs:
        ack = deliver(db, dept.mock_webhook_id, payload)
        obs.update(output=ack)
    append_audit(db, **actor.audit(), tool=f"alert_department:{event}", record_id=g.id, policy_rule=_gate_rule(g),
                 summary=f"{event} for {dept.mock_webhook_id} ({dept.department_name}), {ack['delivery']}: {message}"[:500])
    return ack


def change_category(db: Session, g: Grievance, category_id: str, officer_id: str, reason: str) -> Category:
    """Officer corrects the AI's category. Recorded for the learning loop (the classifier uses the
    latest corrections as examples). SLA, priority and masking follow the new category; the case
    stays with a human (the AI does not take back a case an officer has touched)."""
    new = db.get(Category, category_id)
    if not new:
        raise ActionError(422, f"Unknown category_id {category_id}")
    old = g.category_id
    if old == category_id:
        raise ActionError(409, f"{g.id} is already {category_id}")
    db.add(OfficerCorrection(grievance_id=g.id, old_category=old, new_category=category_id, officer=officer_id))
    g.category_id = category_id
    from app.services.grievance_service import apply_category  # local import: avoids a cycle

    breakdown = g.priority_breakdown or {}
    apply_category(db, g, new, affected=(breakdown.get("affected_population", {}).get("from", "estimate=individual")
                                     .split("=")[-1]), vulnerable_groups=breakdown.get("vulnerability", {}).get("groups"))
    g.gate_decision, g.gate_rule = "HUMAN_REVIEW", "R8_OFFICER_RECLASSIFIED"
    g.gate_reason = f"Officer {officer_id} changed category {old} -> {category_id}: {reason}"
    if g.status in {"SUBMITTED"}:
        change_status(db, g, "IN_REVIEW", "HUMAN_OFFICER", note=g.gate_reason)
    if new.identity_hiding and g.user_id is not None:  # now a protected case: its account goes into the encrypted record
        from app.services.privacy import seal_case

        seal_case(db, g, None)
    append_audit(db, actor="HUMAN_OFFICER", agent=officer_id, tool="change_category", record_id=g.id,
                 trace_id=g.trace_id, policy_rule=f"R8_OFFICER_RECLASSIFIED: {g.gate_reason}",
                 summary=f"Category {old} -> {category_id} ({new.subcategory}). Saved as a classifier example.")
    return new


def escalate(db: Session, g: Grievance, officer_id: str, reason: str) -> dict:
    """Officer escalates a case to the District Grievance Coordination Cell (D020)."""
    actor = Actor(actor="HUMAN_OFFICER", officer_id=officer_id, trace_id=g.trace_id, reason=reason)
    ack = alert_department(db, g, settings.escalation_department_id, "ESCALATION", actor,
                           f"Officer {officer_id} escalated {g.id}: {reason}")
    db.add(Alert(type="ESCALATION", grievance_id=g.id, message=f"Officer {officer_id} escalated {g.id}: {reason}",
                 key=None))
    db.commit()
    return ack


# ---------- citizen actions ----------

def citizen_confirm(db: Session, g: Grievance, note: str | None = None) -> None:
    if g.status != "RESOLVED":
        raise ActionError(409, f"{g.id} is {g.status}; only RESOLVED cases can be confirmed")
    change_status(db, g, "CLOSED", "CITIZEN", note=note or "Citizen confirmed the resolution")
    g.citizen_confirmed = True
    append_audit(db, actor="CITIZEN", tool="confirm_resolution", record_id=g.id, trace_id=g.trace_id,
                 summary=f"Citizen confirmed; case closed. Resolved by {g.resolution_actor}.")
    notify_citizen(db, g, "closed")


def _check_group(db: Session, g: Grievance, wo: WorkOrder) -> None:
    """One order can cover several reports of one incident. The others are not closed with it: an officer checks what each citizen described."""
    if not g.incident_id:
        return
    has_own = select(WorkOrder.grievance_id).where(WorkOrder.status.in_(("CREATED", "SENT", "ACCEPTED")))
    left = list(db.scalars(select(Grievance.id).where(Grievance.incident_id == g.incident_id, Grievance.id != g.id, Grievance.status.in_(OPEN_STATUSES), Grievance.id.not_in(has_own)).order_by(Grievance.id)))
    if left:
        db.add(Alert(type="GROUP_CHECK", grievance_id=left[0], incident_id=g.incident_id,
                     message=f"{wo.id} for {g.incident_id} is {'complete' if wo.status == 'COMPLETED' else 'reported as failed'}. Still open in this group: {', '.join(left)}. Check that the work covers what each citizen reported."))


def complete_work_order(db: Session, wo: WorkOrder, *, success: bool, note: str | None, actor: Actor) -> dict:
    """A department reports back on a work order (the mock department callback)."""
    if wo.status in {"COMPLETED", "FAILED"}:
        raise ActionError(409, f"{wo.id} is already {wo.status}")
    g = db.get(Grievance, wo.grievance_id)
    cat = _cat(db, g)
    if note:  # a department's words are data as well
        clean, refused = split_instructions(mask_pii(note)[0])
        if refused:
            log_refused(db, g, refused, "department note", actor="OFFICER" if actor.actor == "HUMAN_OFFICER" else "SYSTEM", actor_ref=actor.officer_id or f"Dept:{wo.department_id}")
            note = clean or "Reported without a usable note"
    wo.status = "COMPLETED" if success else "FAILED"
    wo.completed_at = utcnow()
    wo.completion_note = note
    human, waits = actor.actor == "HUMAN_OFFICER", None
    wo.completed_by = actor.officer_id if human else f"Dept:{wo.department_id}"
    append_audit(db, actor="HUMAN_OFFICER" if human else "SYSTEM", agent=wo.completed_by, tool="work_order_callback", record_id=g.id,
                 trace_id=g.trace_id, summary=f"{wo.id} reported {wo.status} by {wo.department_id}: {note or '-'}")
    _check_group(db, g, wo)

    if not success:
        g.gate_decision, g.gate_rule = "HUMAN_REVIEW", "R7_WORK_ORDER_FAILED"
        g.gate_reason = f"Department {wo.department_id} could not complete {wo.id}: {note or 'no reason given'}"
        if can_transition(g.status, "IN_REVIEW"):
            change_status(db, g, "IN_REVIEW", "SYSTEM", note=g.gate_reason)
        db.add(Alert(type="WORK_ORDER_FAILED", grievance_id=g.id, message=g.gate_reason))
        append_audit(db, actor="SYSTEM", tool="route_to_human", record_id=g.id, trace_id=g.trace_id,
                     policy_rule=f"R7_WORK_ORDER_FAILED: {g.gate_reason}", summary="Work order failed; sent to officer")
        return {"outcome": "sent_to_officer", "status": g.status}

    # An officer who completes the work order has verified it. A bare department callback resolves only AUTO cases.
    if (human or (g.gate_decision == "AUTO_ROUTE" and ai_may_resolve(cat))) and can_transition(g.status, "RESOLVED") \
            and (waits := closure.blocker(db, g, note)) is None:
        set_status(db, g, "RESOLVED", actor, note=f"Department completed {wo.id}", resolution_text=note or "Work completed")
        return {"outcome": "resolved_awaiting_citizen", "status": g.status}

    if waits:
        append_audit(db, actor="SYSTEM", tool="resolve_waits", record_id=g.id, trace_id=g.trace_id, summary=f"{wo.id} is complete, but {waits}"[:500])
    # Human-handled case: the department's word is not enough; an officer verifies.
    db.add(Alert(type="VERIFY_RESOLUTION", grievance_id=g.id,
                 message=f"{wo.department_id} reports {wo.id} complete on {g.id}; an officer must verify and resolve."))
    append_audit(db, actor="SYSTEM", tool="request_verification", record_id=g.id, trace_id=g.trace_id,
                 policy_rule=_gate_rule(g), summary="Department reported completion; officer verification requested")
    return {"outcome": "officer_must_verify", "status": g.status}
