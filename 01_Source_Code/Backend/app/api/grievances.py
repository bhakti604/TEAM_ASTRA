"""Grievance endpoints. The SECOND safety layer lives in services/actions.py and is shared
with the agents: even if an agent misbehaves, AI resolution of sensitive / human-queue cases
is refused (HTTP 403, logged as BLOCKED), and only the citizen can close a case."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, StrictBool, StrictInt, StrictStr
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.agents.action import issue_held
from app.agents.dispute import run_dispute
from app.api.auth import Filer, note_claims, owned_grievance, require_admin, require_filer, require_officer
from app.api.schemas import AssignIn, CitizenConfirmIn, CitizenDisputeIn, GrievanceCreate, StatusIn
from app.db.models import AuditLog, CaseEvent, CaseTask, Category, Grievance, StatusHistory, TaskTransfer
from app.db.session import get_db
from app.services import closure, draft_log, escalation, policy, privacy, questions, security, tasks
from app.services.access import Who, belongs_to, case_grievance, is_lead, lead_grievance, lead_scope, scope, scoped_grievance
from app.services.authorize import officer_may
from app.services.actions import ActionError, Actor, PolicyBlocked, assign_department, citizen_confirm, set_status
from app.services.clean_json import CleanJSON
from app.services.geo import normalize_taluka
from app.services.grievance_service import UnknownCategory, create_grievance_record
from app.services.lifecycle import OPEN_STATUSES
from app.services.llm import get_llm
from app.services.messages import status_label
from app.services.notify import notifications_for
from app.services.privacy import is_protected
from app.services.tracing import trace_url
from app.utils import iso

router = APIRouter(prefix="/api/grievances", tags=["grievances"], default_response_class=CleanJSON)


# ---------- helpers ----------

def grievance_view(g: Grievance, cat: Category | None, history: list[StatusHistory] | None = None) -> dict:
    """What officers and the citizen app see. Contact details are never returned; identity-hiding
    categories also hide the locality and exact coordinates (taluka level only)."""
    masked, no_place = is_protected(g, cat), privacy.hides_place(g, cat)
    view = {
        "id": g.id, "citizen_ref": g.citizen_ref, "identity_masked": masked,
        "channel": g.channel, "language": g.language, "raw_text": privacy.text_for_officers(g, cat, g.raw_text), "description": privacy.text_for_officers(g, cat, g.description),
        "privacy": privacy.mode_of(g), "privacy_topics": g.privacy_topics or [],
        "category_id": g.category_id,
        "category": f"{cat.category} / {cat.subcategory}" if cat else None,
        "sensitive": bool(cat and cat.sensitive) or bool(g.sensitive_signal),
        "sensitive_signal": bool(g.sensitive_signal),
        "confidence": g.confidence,
        "taluka": g.taluka, "locality": None if no_place else g.locality,
        "lat": None if no_place else g.lat, "lng": None if no_place else g.lng,
        "urgency": g.urgency, "priority_score": g.priority_score, "priority_breakdown": g.priority_breakdown,
        "sentiment": g.sentiment, "status": g.status,
        "assigned_dept": g.assigned_dept, "policy_dept": g.policy_dept, "assignee": g.assignee, "assigned_officer": g.assigned_officer, "incident_id": g.incident_id,
        "duplicate_suggestions": g.duplicate_suggestions,
        "due_at": iso(g.due_at), "breach_risk": g.breach_risk,
        "gate": {"decision": g.gate_decision, "rule": g.gate_rule, "reason": g.gate_reason},
        "resolution_text": g.resolution_text, "resolution_actor": g.resolution_actor,
        "citizen_confirmed": g.citizen_confirmed, "dispute_count": g.dispute_count,
        "trace_id": g.trace_id, "created_at": iso(g.created_at), "updated_at": iso(g.updated_at),
        "resolved_at": iso(g.resolved_at), "closed_at": iso(g.closed_at),
    }
    if history is not None:
        view["status_history"] = [
            {"old": h.old_status, "new": h.new_status, "actor": h.actor, "note": h.note, "timestamp": iso(h.timestamp)}
            for h in history
        ]
    return view


LIMITED = ("id", "citizen_ref", "identity_masked", "taluka", "urgency", "status", "assigned_dept", "policy_dept", "due_at", "created_at", "updated_at", "resolved_at", "closed_at", "privacy")


def limited_view(g: Grievance, cat: Category | None) -> dict:
    """For a department that only has a task in the case. Its instructions are in the task; the citizen's words stay with the leading department."""
    full, personal_ = grievance_view(g, cat), bool(privacy.topics_of(g)) or bool(cat and cat.sensitive and cat.category_id != "C010")
    return {**{k: None for k in full}, **{k: full[k] for k in LIMITED}, "limited": True, "privacy_topics": [], "duplicate_suggestions": None, "dispute_count": 0,
            "gate": {"decision": None, "rule": None, "reason": None}, "sensitive": False, "sensitive_signal": False, "citizen_confirmed": g.citizen_confirmed,
            "category": None if personal_ else full["category"], "locality": None if personal_ else g.locality}


def policy_view(db: Session, g: Grievance, cat: Category | None, lang: str = "en") -> dict:
    """What the active policy says about this case, and what the citizen still has to answer."""
    eff, masked = policy.effective_for(db, g), is_protected(g, cat)
    fields = policy.active(db).fields
    answers = [{"field_id": k, "prompt": fields[k].prompt if k in fields else k,
                "value": "hidden (protected case)" if masked and isinstance(v, str) and (k not in fields or fields[k].type == "text") else v}
               for k, v in (g.answers or {}).items()]
    return {"policy": {"version": g.policy_version, "department_id": eff.department_id if eff else None, "sla_days": eff.sla_days if eff else None,
                       "review_required": eff.review_required if eff else True, "local_rule": bool(eff and eff.local_rule),
                       "evidence_mode": eff.evidence_mode if eff else None, "escalation_hours": list(eff.escalation_hours) if eff else None},
            "escalation": {"level": g.escalation_level or 0, "level_name": escalation.LEVELS[g.escalation_level or 0], "owner": g.assignee,
                           "deadline": iso(escalation.current_deadline(g)), "original_deadline": iso(g.due_at), "needs_intervention": bool(g.needs_intervention)},
            "reopening": _reopening(g),
            "resolve_blocker": closure.blocker(db, g, "x" * 5) if g.status in OPEN_STATUSES else None,
            "answers": answers, "questions": questions.pending(db, g, lang)}


def _reopening(g: Grievance) -> dict | None:
    """Why the case is open again: the citizen's words, and what it was before."""
    if not (g.dispute_count and (all_ := (g.ai_details or {}).get("disputes"))):
        return None
    d = all_[-1]
    return {"count": g.dispute_count, "at": d.get("at"), "type": d.get("dispute_type"), "explanation": d.get("reason"), "summary": d.get("summary_en"),
            "previous_status": d.get("previous_status"), "previous_resolution": d.get("previous_resolution"), "resolved_at": d.get("resolved_at")}


def _history(db: Session, gid: str) -> list[StatusHistory]:
    return list(db.scalars(select(StatusHistory).where(StatusHistory.grievance_id == gid).order_by(StatusHistory.id)))


# ---------- endpoints ----------

@router.post("", status_code=201, dependencies=[Depends(require_admin)])
def create_grievance(body: GrievanceCreate, db: Session = Depends(get_db)):
    """Direct filing with an optional known category (manual entry, tests). The agent flow
    uses POST /api/intake/draft then /api/intake/submit instead."""
    try:
        g = create_grievance_record(db, body)
    except UnknownCategory:
        raise HTTPException(422, f"Unknown category_id {body.category_id}")
    cat = db.get(Category, g.category_id) if g.category_id else None
    return grievance_view(g, cat, _history(db, g.id))


SORTS = {
    "priority": (Grievance.priority_score.desc().nulls_last(), Grievance.created_at.desc()),
    "newest": (Grievance.created_at.desc(),),
    "oldest": (Grievance.created_at.asc(),),
    # finished cases have no deadline to meet; a senior officer may have set a later one
    "deadline": (case((Grievance.status.in_(OPEN_STATUSES), 0), else_=1), func.coalesce(Grievance.escalation_due_at, Grievance.due_at).asc().nulls_last()),
    "updated": (Grievance.updated_at.desc(),),
}


@router.get("", dependencies=[Depends(require_officer)])
def list_grievances(status: str | None = None, gate: str | None = None, department_id: str | None = None,
                    taluka: str | None = None, category_id: str | None = None, incident_id: str | None = None,
                    limit: int = Query(100, le=500), offset: int = Query(0, ge=0), mine: bool = False,
                    sort: Literal["priority", "newest", "oldest", "deadline", "updated"] = "priority", open_only: bool = False, db: Session = Depends(get_db),
                    who: Who = Depends(require_officer)):
    q = select(Grievance).where(*scope(who))
    if mine:
        q = q.where(Grievance.assigned_officer == who.username)
    if status:
        q = q.where(Grievance.status == status)
    if gate:
        q = q.where(Grievance.gate_decision == gate)
    if open_only:
        q = q.where(Grievance.status.in_(OPEN_STATUSES))
    if department_id == "none":
        q = q.where(Grievance.assigned_dept.is_(None))
    elif department_id:  # also the cases that still wait for a person
        q = q.where(belongs_to(department_id))
    if taluka:
        q = q.where(Grievance.taluka == normalize_taluka(taluka))
    if category_id:
        q = q.where(Grievance.category_id == category_id)
    if incident_id:
        q = q.where(Grievance.incident_id == incident_id)
    q = q.order_by(*SORTS[sort], Grievance.id.desc()).limit(limit).offset(offset)
    rows = list(db.scalars(q))
    cats = {c.category_id: c for c in db.scalars(select(Category))}
    lead = set(db.scalars(select(Grievance.id).where(Grievance.id.in_([g.id for g in rows]), *lead_scope(who))))
    return [(grievance_view if g.id in lead else limited_view)(g, cats.get(g.category_id)) for g in rows]


@router.get("/{gid}", dependencies=[Depends(require_officer)])
def read_grievance(gid: str, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    g = scoped_grievance(db, who, gid)
    if not is_lead(db, who, g):
        return limited_view(g, db.get(Category, g.category_id) if g.category_id else None)
    return _view(db, g)


@router.get("/{gid}/why", dependencies=[Depends(require_officer)])
def read_why(gid: str, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    case_grievance(db, who, gid)
    return why_card(gid, db)


def why_card(gid: str, db: Session) -> dict:
    """The "Why?" card: confidence breakdown, evidence, exact policy rule and the agent path.
    Everything AI-produced is labelled as a recommendation."""
    g = db.get(Grievance, gid)
    cat = db.get(Category, g.category_id) if g.category_id else None
    d = g.ai_details or {}
    steps = db.scalars(select(AuditLog).where(AuditLog.record_id == gid).order_by(AuditLog.id)).all()
    return {
        "grievance_id": gid,
        "label": "AI recommendation - an officer can override any of this",
        "category": {"id": g.category_id, "name": f"{cat.category} / {cat.subcategory}" if cat else None,
                     "sensitive": bool(cat and cat.sensitive), "identity_hiding": bool(cat and cat.identity_hiding),
                     "sensitive_signal": bool(g.sensitive_signal), "identity_masked": is_protected(g, cat)},
        "confidence": {"value": g.confidence, **{k: (d.get("classification") or {}).get(k) for k in
                       ("llm_score", "knn_agree", "knn_votes", "formula", "alternates", "rationale", "error")}},
        "gate": {"decision": g.gate_decision, "rule": g.gate_rule, "reason": g.gate_reason},
        "evidence": {"summary": d.get("evidence_summary"), "similar_cases": (d.get("similar_cases") or [])[:3],
                     "note": "Past cases are evidence only; they never set the category or the policy decision."},
        "duplicates": {"incident_id": g.incident_id, "result": d.get("duplicate"),
                       "suggestions": g.duplicate_suggestions},
        "priority": {"score": g.priority_score, "breakdown": g.priority_breakdown},
        "safety_signals": d.get("signals"),
        "refused_instructions": d.get("refused_instructions") or [],
        "security_events": security.for_case(db, gid),
        "agent_path": [{"agent": s.agent or s.actor, "tool": s.tool, "model": s.model, "confidence": s.confidence,
                        "outcome": s.outcome, "summary": s.summary, "timestamp": s.timestamp} for s in steps],
        "trace_id": g.trace_id,
        "trace_url": trace_url(g.trace_id),
    }


def _actor(db: Session, body, who: Who, g: Grievance) -> Actor:
    """The actor comes from the session. A person can never write an entry in the name of the AI or of a colleague."""
    if who.service:
        return Actor(actor=body.actor, agent=body.agent, model=body.model, confidence=body.confidence,
                     reason=body.reason, trace_id=body.trace_id, officer_id=body.officer_id or who.username)
    if body.actor != "HUMAN_OFFICER":
        security.denied(db, category="ROLE_SPOOF", event_type="ROLE_SPOOF", actor="ADMIN" if who.is_admin else "OFFICER", actor_ref=who.username, action=f"act as {body.actor}", g=g,
                        reason="A signed-in officer cannot act as the AI or the system")
        raise HTTPException(403, "A signed-in officer cannot act as the AI or the system")
    return Actor(actor="HUMAN_OFFICER", officer_id=who.username, reason=body.reason, trace_id=body.trace_id)


def _run(db: Session, fn, *args, **kwargs):
    """Map action-layer outcomes to HTTP: policy block -> 403, lifecycle error -> 409/422."""
    try:
        return fn(*args, **kwargs)
    except PolicyBlocked as e:
        raise HTTPException(403, {"blocked": True, "rule": e.rule, "reason": e.reason})
    except ActionError as e:
        raise HTTPException(e.status_code, e.message)


def _view(db: Session, g: Grievance) -> dict:
    cat = db.get(Category, g.category_id) if g.category_id else None
    return {**grievance_view(g, cat, _history(db, g.id)), **policy_view(db, g, cat)}


@router.patch("/{gid}/assign", dependencies=[Depends(require_officer)])
def assign(gid: str, body: AssignIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    g = officer_may(db, who, "assign_department", gid)
    _run(db, assign_department, db, g, body.department_id, _actor(db, body, who, g), officer_username=body.officer_username)
    return _view(db, g)


@router.patch("/{gid}/status", dependencies=[Depends(require_officer)])
def update_status(gid: str, body: StatusIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    g = officer_may(db, who, "update_status", gid)
    _run(db, set_status, db, g, body.status, _actor(db, body, who, g), note=body.note, resolution_text=body.resolution_text)
    return _view(db, g)


@router.post("/{gid}/confirm", dependencies=[Depends(note_claims)])
def citizen_confirm_endpoint(gid: str, body: CitizenConfirmIn, db: Session = Depends(get_db),
                             user: Filer = Depends(require_filer)):
    """Citizen confirms the fix. This is the only way a case becomes CLOSED."""
    g = owned_grievance(db, user, gid)
    _run(db, citizen_confirm, db, g, body.note)
    return _view(db, g)


@router.post("/{gid}/dispute", dependencies=[Depends(note_claims)])
def citizen_dispute(gid: str, body: CitizenDisputeIn, db: Session = Depends(get_db),
                    user: Filer = Depends(require_filer)):
    """Citizen disputes the fix. The Dispute agent reopens it, raises priority, sends it to a
    human, alerts the department and escalates to D020 when needed."""
    g = owned_grievance(db, user, gid)
    result = _run(db, run_dispute, db, get_llm(), g, body.reason)
    return {**_view(db, g), "dispute": result}


@router.get("/{gid}/timeline")
def case_timeline(gid: str, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """Everything that happened to one complaint, in order: status, policy changes, every deadline, escalations, hand-offs."""
    g = case_grievance(db, who, gid)
    items = [{"at": iso(h.timestamp), "kind": "STATUS", "text": f"{h.old_status or 'NEW'} -> {h.new_status}" + (f": {h.note}" if h.note else ""), "by": h.actor, "data": {}}
             for h in _history(db, gid)]
    items += [{"at": iso(e.at), "kind": e.kind, "text": e.message, "by": e.data.get("by", "SYSTEM"), "data": e.data}
              for e in db.scalars(select(CaseEvent).where(CaseEvent.grievance_id == gid).order_by(CaseEvent.id))]
    items += [{"at": iso(m.at), "kind": "HANDOFF", "text": f"{m.task_id}: {m.from_dept} -> {m.to_dept} ({m.outcome.lower()}). {m.reason}", "by": m.by, "data": {}}
              for m in db.scalars(select(TaskTransfer).join(CaseTask, CaseTask.id == TaskTransfer.task_id).where(CaseTask.grievance_id == gid))]
    items += [{"at": e["at"], "kind": e["kind"], "text": e["text"], "by": "SYSTEM" if e["kind"] in ("DRAFT_REMINDER", "DRAFT_FLAGGED") else "CITIZEN", "data": {}} for e in draft_log.history(db, gid=gid)]
    items.sort(key=lambda x: x["at"])
    return {"id": gid, "filed_at": iso(g.created_at), "original_deadline": iso(g.due_at), "current_deadline": iso(escalation.current_deadline(g)),
            "level": g.escalation_level or 0, "level_name": escalation.LEVELS[g.escalation_level or 0], "owner": g.assignee,
            "needs_intervention": bool(g.needs_intervention), "items": items}


class TakeOverIn(BaseModel):
    note: str = Field(min_length=3, max_length=500)
    hours: int = Field(default=24, ge=1, le=720)


@router.post("/{gid}/take-over")
def take_over(gid: str, body: TakeOverIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """A senior person takes responsibility for a case that ran out of levels, with a new deadline."""
    g = officer_may(db, who, "take_over", gid)
    if g.status not in OPEN_STATUSES:
        raise HTTPException(409, f"{g.id} is {g.status}")
    escalation.take_over(db, g, who.username, body.note.strip(), body.hours)
    return _view(db, g)


class AnswersIn(BaseModel):
    answers: dict[str, StrictBool | StrictInt | StrictStr] = Field(max_length=20)


def _answer(db: Session, g: Grievance, body: AnswersIn, **by) -> list[dict]:
    if g.status == "CLOSED":
        raise HTTPException(409, f"{g.id} is closed")
    rejected = questions.save_answers(db, g, body.answers, **by)
    with privacy.inside(privacy.stays_inside(g)):
        issue_held(db, get_llm(), g)
    return rejected


@router.post("/{gid}/answers", dependencies=[Depends(note_claims)])
def citizen_answers(gid: str, body: AnswersIn, lang: str | None = None, db: Session = Depends(get_db), user: Filer = Depends(require_filer)):
    """The citizen answers the questions the active policy asks. The case keeps its number; other answers are kept."""
    g = owned_grievance(db, user, gid)
    rejected = _answer(db, g, body)
    return {"id": g.id, "rejected": rejected, "questions": questions.pending(db, g, lang or g.language)}


@router.post("/{gid}/answers/officer")
def officer_answers(gid: str, body: AnswersIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """An officer enters what the citizen told them, e.g. on the phone."""
    g = lead_grievance(db, who, gid)
    rejected = _answer(db, g, body, by="HUMAN_OFFICER", officer=who.username)
    return {**_view(db, g), "rejected": rejected}


@router.get("/{gid}/notifications", dependencies=[Depends(require_officer)])
def list_notifications(gid: str, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """Every message sent about this grievance (recipient masked)."""
    case_grievance(db, who, gid)
    return [{"id": n.id, "event": n.event, "channel": n.channel, "language": n.language, "message": n.message,
             "recipient": n.recipient_masked, "provider": n.provider, "status": n.status,
             "created_at": iso(n.created_at)} for n in notifications_for(db, gid)]


@router.get("/{gid}/track")
def track(gid: str, lang: str | None = None, db: Session = Depends(get_db), user: Filer = Depends(require_filer)):
    """Citizen tracking ("GRV-... status?"): status in the citizen's language, latest update and
    what they can do next. Text is ready for text-to-speech (Phase 5). Signed-in owner only."""
    g = owned_grievance(db, user, gid)
    gid = g.id
    lang = lang or g.language
    in_app = [n for n in notifications_for(db, gid) if n.channel == "in_app"]
    # Citizen-safe: status labels and our own messages only; officer notes and gate reasons stay internal.
    timeline = [{"status": h.new_status, "label": status_label(h.new_status, lang), "at": iso(h.timestamp)}
                for h in _history(db, gid)]
    return {"id": g.id, "status": g.status, "status_label": status_label(g.status, lang), "language": g.language,
            "steps": [{"department": policy.active(db).departments.get(t.department_id), "done": t.status == "DONE"} for t in
                      db.scalars(select(CaseTask).where(CaseTask.grievance_id == gid, CaseTask.status != "CANCELLED").order_by(CaseTask.id))],
            "departments": tasks.for_citizen(db, g),
            "privacy": {"mode": privacy.mode_of(g), "protected": is_protected(g, db.get(Category, g.category_id) if g.category_id else None),
                        "opened": [{"at": iso(a.at), "purpose": a.purpose} for a in privacy.viewings(db, gid)]},
            "current_deadline": iso(escalation.current_deadline(g)), "level": g.escalation_level or 0,
            "questions": questions.pending(db, g, lang) if g.status != "CLOSED" else [],
            "due_at": iso(g.due_at), "latest_message": in_app[-1].message if in_app else None,
            "messages": [{"event": n.event, "message": n.message, "at": iso(n.created_at)} for n in in_app],
            "timeline": timeline, "dispute_count": g.dispute_count,
            "can_confirm": g.status == "RESOLVED", "can_dispute": g.status in {"RESOLVED", "CLOSED"}}
