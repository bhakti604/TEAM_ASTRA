"""One place that answers "may this actor do this to this case?".

- People: officer_may() checks the signed-in account (read from the database on every request, see api/auth.py) against PERMISSIONS and
  the case's department and taluka. A role written in the request is never used.
- Every action on a case, whoever calls it: authorize(). For the AI it is an allow-list, checked against the active policy.
  A model's suggestion, its confidence and any text in the complaint are not permissions.
Every refusal is written to the security log and the audit chain."""
from sqlalchemy.orm import Session

from app.agents.policy_gate import ai_may_resolve
from app.db.models import Category, Grievance
from app.services import access, policy, security
from app.services.access import Who
from app.services.audit_chain import append_audit

# what an officer needs: lead = leads the case, view = may see it, senior / admin = level
PERMISSIONS = {"assign_department": "lead", "update_status": "lead", "create_work_order": "lead", "update_work_order": "lead", "change_category": "lead", "escalate": "lead",
               "reply": "lead", "draft_reply": "view", "take_over": "senior", "activate_policy": "admin", "manage_officers": "admin", "view_audit_log": "admin"}
# what the AI may ever attempt. Closing, reopening, re-classifying, escalating levels, policy and accounts are not on the list.
AI_ACTIONS = {"assign_department", "create_work_order", "update_status", "alert_department"}


class PolicyBlocked(Exception):
    def __init__(self, rule: str, reason: str):
        super().__init__(f"{rule}: {reason}")
        self.rule, self.reason = rule, reason


def officer_may(db: Session, who: Who, action: str, gid: str | None = None) -> Grievance | None:
    need = PERMISSIONS[action]
    if need == "admin":
        access.require_scope(who.is_admin, db=db, who=who, action=action)
        return None
    if need == "lead":
        return access.lead_grievance(db, who, gid, action)
    g = access.case_grievance(db, who, gid, action)
    if need == "senior":
        access.require_scope(who.is_senior, "Only a senior officer or administrator can take over a case", db=db, who=who, action=action, g=g)
    return g


def _ai_problem(db: Session, action: str, g: Grievance, department_id: str | None, status: str | None) -> tuple[str, str] | None:
    if action not in AI_ACTIONS:
        return "API_GUARD_ACTION", f"The AI has no permission for '{action}'; only a signed-in person may do this."
    if action == "alert_department":
        return None
    cat = db.get(Category, g.category_id) if g.category_id else None
    if action == "update_status":
        if status == "IN_REVIEW":  # handing a case to a person is always allowed
            return None
        if status not in ("IN_PROGRESS", "RESOLVED"):
            return "API_GUARD_ACTION", f"The AI may not set the status {status}."
        if status == "RESOLVED" and not ai_may_resolve(cat):
            flags = f"sensitive={cat.sensitive}, identity_hiding={cat.identity_hiding}, auto_resolution_allowed={cat.auto_resolution_allowed}" if cat else "category unknown"
            return "API_GUARD_SENSITIVE", f"AI may not resolve {g.category_id or 'an unclassified case'} ({flags})."
    if g.gate_decision != "AUTO_ROUTE":
        return "API_GUARD_HUMAN_QUEUE", f"{g.id} is in the human review queue (gate={g.gate_decision}); only an officer may do this."
    if department_id:
        eff = policy.effective_for(db, g)
        if eff is None or department_id not in {eff.department_id, g.assigned_dept}:
            return "API_GUARD_DEPARTMENT", (f"The active policy gives {g.category_id} in {g.taluka or 'the district'} to {eff.department_id if eff else 'nobody'}; "
                                            f"the AI may not send {g.id} to {department_id}.")
    return None


def authorize(db: Session, action: str, actor, g: Grievance, *, department_id: str | None = None, status: str | None = None) -> None:
    """Called by every function in services/actions.py before it changes anything. Raises PolicyBlocked."""
    if actor.actor != "AI_SYSTEM" or not (problem := _ai_problem(db, action, g, department_id, status)):
        return
    rule, reason = problem
    db.rollback()
    e = security.add(db, event_type="UNAUTHORIZED_ACTION", category="UNAUTHORIZED_ACTION", actor="AI_SYSTEM", actor_ref=actor.agent, g=g, source="ai action", model=actor.model,
                     confidence=actor.confidence, action=f"{action}" + (f" -> {department_id or status}" if department_id or status else ""), reason=f"{rule}: {reason}", trace_id=actor.trace_id)
    append_audit(db, **{**actor.audit(), "confidence": actor.confidence if actor.confidence is not None else 0.0, "model": actor.model or "unknown", "trace_id": actor.trace_id or g.trace_id},
                 tool=action, record_id=g.id, policy_rule=f"{rule}: {reason}", summary=f"BLOCKED {action} [{e.id}]: {reason}", outcome="BLOCKED")
    raise PolicyBlocked(rule, reason)
