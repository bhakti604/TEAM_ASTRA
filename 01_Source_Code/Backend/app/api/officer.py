"""Officer dashboard endpoints: correct a category, escalate, copilot reply, queue summary,
hotspot map, and "Ask the district". Contact details never leave the backend."""
import uuid
from collections import defaultdict
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.auth import require_district, require_officer
from app.agents.copilot import UnsafeOutput, draft_reply
from app.agents.sql_agent import AskError, ask
from app.api.grievances import _run, _view
from app.db.models import Alert, CaseMessage, CaseTask, Category, Department, Grievance, OfficerCorrection
from app.db.session import get_db
from app.services.access import lead_scope, scope, Who
from app.services.actions import change_category, escalate
from app.services.audit_chain import append_audit
from app.services.authorize import officer_may
from app.services.clean_json import CleanJSON
from app.services.geo import TALUKA_COORDS
from app.services.lifecycle import OPEN_STATUSES
from app.services import privacy
from app.services.llm import LLMError, get_llm
from app.services.offline_ai import OfflineUnsupported
from app.services.notify import notify_officer_reply
from app.services.privacy import is_protected
from app.services.ratelimit import limit
from app.services.tracing import flush, hide_text, trace_root
from app.utils import utcnow

router = APIRouter(tags=["officer"], dependencies=[Depends(require_officer)], default_response_class=CleanJSON)


class CategoryIn(BaseModel):
    officer_id: str | None = Field(default=None, max_length=60)  # ignored: taken from the session
    category_id: str
    reason: str = Field(min_length=2, max_length=500)


class EscalateIn(BaseModel):
    officer_id: str | None = Field(default=None, max_length=60)  # ignored: taken from the session
    reason: str = Field(min_length=2, max_length=500)


class DraftReplyIn(BaseModel):
    officer_id: str | None = Field(default=None, max_length=60)  # ignored: taken from the session
    note: str | None = Field(default=None, max_length=500)


class ReplyIn(BaseModel):
    officer_id: str | None = Field(default=None, max_length=60)  # ignored: taken from the session
    message: str = Field(min_length=2, max_length=1500)


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    officer_id: str | None = None


@router.patch("/api/grievances/{gid}/category")
def correct_category(gid: str, body: CategoryIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """Officer fixes the AI's category; saved as a classifier example (learning loop)."""
    g = officer_may(db, who, "change_category", gid)
    _run(db, change_category, db, g, body.category_id, who.username, body.reason)
    return _view(db, g)


@router.post("/api/grievances/{gid}/escalate")
def escalate_case(gid: str, body: EscalateIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    g = officer_may(db, who, "escalate", gid)
    ack = escalate(db, g, who.username, body.reason)
    return {**_view(db, g), "escalation": ack}


@router.post("/api/grievances/{gid}/draft-reply")
def copilot_draft(gid: str, body: DraftReplyIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """AI draft of a reply in the citizen's language. Nothing is sent until the officer approves."""
    g = officer_may(db, who, "draft_reply", gid)
    hidden = is_protected(g, db.get(Category, g.category_id) if g.category_id else None)
    with hide_text(hidden), trace_root("OfficerCopilot", trace_id=g.trace_id, session_id=g.id, as_type="agent", tags=["copilot"],
                    input={"grievance_id": g.id, "note": body.note}) as obs:
        try:
            with privacy.inside(privacy.stays_inside(g)):
                draft, model = draft_reply(get_llm(), db, g, body.note, who.username)
        except LLMError:
            raise HTTPException(503, "The copilot is busy; please write the reply yourself or try again.")
        except UnsafeOutput as e:
            raise HTTPException(422, str(e))
        obs.update(output=draft)
    append_audit(db, actor="AI_SYSTEM", agent="OfficerCopilot", model=model, confidence=0.8, tool="draft_reply",
                 record_id=g.id, trace_id=g.trace_id,
                 summary=f"Drafted a {draft['language']} reply for {who.username} to review (not sent)")
    flush()
    return draft


@router.post("/api/grievances/{gid}/reply")
def officer_reply(gid: str, body: ReplyIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """Send the officer-approved message (in-app + WhatsApp/email; sensitive cases in-app only)."""
    g = officer_may(db, who, "reply", gid)
    sent = notify_officer_reply(db, g, body.message.strip(), who.username)
    return {"sent": [{"channel": n.channel, "status": n.status, "recipient": n.recipient_masked} for n in sent]}


@router.get("/api/officer/summary")
def summary(db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """Headline numbers for the dashboard."""
    mine = lead_scope(who)
    now = utcnow()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)

    def count(*where):
        return db.scalar(select(func.count()).select_from(Grievance).where(*mine, *where)) or 0

    open_ = Grievance.status.in_(OPEN_STATUSES)
    dept = db.get(Department, who.department_id) if who.department_id else None
    return {
        # what this dashboard covers, so an officer knows why another department's complaint is not here
        "scope": {"role": who.role, "level": who.level, "department_id": who.department_id, "department": dept.department_name if dept else None,
                  "talukas": who.talukas, "district": not mine},
        "new_24h": count(Grievance.created_at >= now - timedelta(hours=24)),
        "unassigned": count(open_, Grievance.assigned_dept.is_(None)),
        "open": count(open_),
        "human_queue": count(open_, Grievance.gate_decision == "HUMAN_REVIEW"),
        "auto_routed_today": count(Grievance.gate_decision == "AUTO_ROUTE", Grievance.created_at >= today),
        "filed_today": count(Grievance.created_at >= today),
        "overdue": count(open_, Grievance.due_at < now),
        "due_24h": count(open_, Grievance.due_at >= now, Grievance.due_at < now + timedelta(hours=24)),
        "unacknowledged_alerts": db.scalar(select(func.count()).select_from(Alert).where(
            Alert.acknowledged.is_(False), *([Alert.grievance_id.in_(select(Grievance.id).where(*mine))] if mine else []))) or 0,
        "assigned_to_me": count(open_, Grievance.assigned_officer == who.username),
        "needs_intervention": count(open_, Grievance.needs_intervention.is_(True)),
        "escalated": count(open_, Grievance.escalation_level > 0),
        "open_incidents": db.scalar(select(func.count(func.distinct(Grievance.incident_id))).where(
            *mine, open_, Grievance.incident_id.is_not(None))) or 0,
        "officer_corrections": db.scalar(select(func.count()).select_from(OfficerCorrection)) or 0,
    }


@router.get("/api/officer/overview")
def overview(db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """The signed-in officer and the work of their department, counted now. The department comes from the account, never from the request."""
    mine, now = lead_scope(who), utcnow()
    dept = db.get(Department, who.department_id) if who.department_id else None

    def count(*where):
        return db.scalar(select(func.count()).select_from(Grievance).where(*mine, *where)) or 0

    open_ = Grievance.status.in_(OPEN_STATUSES)
    mine_open = select(Grievance.id).where(*mine, open_)
    task_q = [CaseTask.status != "CANCELLED", CaseTask.grievance_id.in_(select(Grievance.id).where(*scope(who), open_))]
    if not who.sees_district:
        task_q.append(CaseTask.department_id == who.department_id)
    states = dict(db.execute(select(CaseTask.status, func.count()).where(*task_q).group_by(CaseTask.status)).all())
    own = select(CaseTask.grievance_id).where(*task_q)
    shared = select(CaseTask.grievance_id).where(CaseTask.status != "CANCELLED", CaseTask.grievance_id.in_(own)).group_by(CaseTask.grievance_id).having(func.count(func.distinct(CaseTask.department_id)) > 1)
    photo_cases = [e for e in db.scalars(select(Grievance.evidence).where(*mine, open_, Grievance.evidence.is_not(None))) if e and e.get("after") and e.get("decision") in (None, "MORE_REQUESTED")]
    done = list(db.execute(select(Grievance.created_at, Grievance.resolved_at, Grievance.due_at).where(*mine, Grievance.resolved_at.is_not(None), Grievance.resolved_at >= now - timedelta(days=90))))
    timed = [r for r in done if r.due_at]
    return {
        "officer": {**who.view(), "department": dept.department_name if dept else None, "department_talukas": (dept.jurisdiction_talukas or []) if dept else [], "district": who.sees_district},
        "cases": {"new": count(open_, Grievance.created_at >= now - timedelta(hours=24)), "pending": count(Grievance.status.in_(("SUBMITTED", "IN_REVIEW", "REOPENED"))), "assigned": count(Grievance.status == "ASSIGNED"),
                  "in_progress": count(Grievance.status == "IN_PROGRESS"), "completed": count(Grievance.status.in_(("RESOLVED", "CLOSED"))), "overdue": count(open_, Grievance.due_at < now),
                  "due_24h": count(open_, Grievance.due_at >= now, Grievance.due_at < now + timedelta(hours=24)), "high_priority": count(open_, Grievance.priority_score >= 70)},
        "tasks": {"open": sum(n for s, n in states.items() if s != "DONE"), "ready": states.get("READY", 0), "waiting": states.get("WAITING", 0), "in_progress": states.get("IN_PROGRESS", 0), "done": states.get("DONE", 0),
                  "shared_cases": db.scalar(select(func.count()).select_from(shared.subquery())) or 0},
        "replies": db.scalar(select(func.count(func.distinct(CaseMessage.grievance_id))).where(CaseMessage.seen_by.is_(None), CaseMessage.grievance_id.in_(mine_open))) or 0,
        "evidence_to_check": len(photo_cases),
        "performance": {"days": 90, "resolved": len(done), "in_time": sum(r.resolved_at <= r.due_at for r in timed) if timed else None, "with_deadline": len(timed),
                        "average_days": round(sum((r.resolved_at - r.created_at).total_seconds() for r in done) / len(done) / 86400, 1) if done else None},
    }


@router.get("/api/map/hotspots")
def hotspots(days: int = Query(30, ge=1, le=365), db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """Complaints per taluka (taluka centres only; never exact points, so sensitive cases stay anonymous)."""
    since = utcnow() - timedelta(days=days)
    cats = {c.category_id: c for c in db.scalars(select(Category))}
    agg: dict[str, dict] = defaultdict(lambda: {"total": 0, "open": 0, "sensitive": 0, "overdue": 0,
                                                "by_category": defaultdict(int), "risk_sum": 0.0, "risk_n": 0})
    now = utcnow()
    for g in db.scalars(select(Grievance).where(*lead_scope(who), Grievance.created_at >= since, Grievance.taluka.is_not(None))):
        a = agg[g.taluka]
        a["total"] += 1
        cat = cats.get(g.category_id)
        if g.status in OPEN_STATUSES:
            a["open"] += 1
            if g.due_at and g.due_at < now:
                a["overdue"] += 1
            if g.breach_risk is not None:
                a["risk_sum"] += g.breach_risk
                a["risk_n"] += 1
        if is_protected(g, cat):
            a["sensitive"] += 1
        else:  # sensitive categories are counted, never itemised on the map
            a["by_category"][cat.subcategory if cat else "Unclassified"] += 1
    out = []
    for taluka, (lat, lng) in TALUKA_COORDS.items():
        a = agg.get(taluka)
        if not a:
            out.append({"taluka": taluka, "lat": lat, "lng": lng, "total": 0, "open": 0, "sensitive": 0,
                        "overdue": 0, "avg_breach_risk": None, "top_categories": []})
            continue
        top = sorted(a["by_category"].items(), key=lambda kv: -kv[1])[:3]
        out.append({"taluka": taluka, "lat": lat, "lng": lng, "total": a["total"], "open": a["open"],
                    "sensitive": a["sensitive"], "overdue": a["overdue"],
                    "avg_breach_risk": round(a["risk_sum"] / a["risk_n"], 2) if a["risk_n"] else None,
                    "top_categories": [{"name": n, "count": c} for n, c in top]})
    return {"days": days, "talukas": out}


@router.post("/api/ask")
def ask_the_district(body: AskIn, db: Session = Depends(get_db), who: Who = Depends(require_district)):
    """Plain-language question -> read-only SQL over PII-free views -> rows + chart hint."""
    limit(f"ask:{who.username}", 20, 60)
    with trace_root("AskTheDistrict", trace_id=uuid.uuid4().hex, as_type="agent", tags=["sql"],
                    input={"question": body.question}) as obs:
        try:
            result = ask(get_llm(), body.question)
        except OfflineUnsupported as e:
            raise HTTPException(422, str(e))
        except LLMError:
            raise HTTPException(503, "The assistant is busy; please try again.")
        except AskError as e:
            raise HTTPException(422, str(e))
        obs.update(output={k: result[k] for k in ("sql", "explanation", "columns", "truncated")})
    append_audit(db, actor="AI_SYSTEM", agent="SQLAgent", model=result["model"], confidence=0.8, tool="ask_the_district",
                 summary=f"Q: {body.question[:200]} | SQL: {result['sql'][:280]}")
    flush()
    return result
