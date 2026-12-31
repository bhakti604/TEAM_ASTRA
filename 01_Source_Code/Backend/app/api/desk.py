"""The desk of people who coordinate: supervisors and senior officers see their department, the coordination cell and
administrators see the district. A duty officer has no desk; their work is in the queue and on the task board."""
from collections import defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.auth import require_officer
from app.db.models import CaseTask, Category, Department, Grievance, Officer
from app.db.session import get_db
from app.services import escalation, tasks
from app.services.access import Who, lead_scope, require_scope
from app.services.clean_json import CleanJSON
from app.services.lifecycle import OPEN_STATUSES
from app.services.privacy import topics_of
from app.utils import iso, utcnow

router = APIRouter(prefix="/api/desk", tags=["desk"], default_response_class=CleanJSON)
LIMIT = 50


def _case(g: Grievance, cats: dict, names: dict) -> dict:
    c = cats.get(g.category_id)
    return {"id": g.id, "category": None if topics_of(g) or (c and c.sensitive) else c.subcategory if c else None, "status": g.status, "taluka": g.taluka, "lead": g.assigned_dept or g.policy_dept,
            "lead_name": names.get(g.assigned_dept or g.policy_dept), "owner": g.assignee, "officer": g.assigned_officer, "deadline": iso(escalation.current_deadline(g)),
            "level": g.escalation_level or 0, "disputes": g.dispute_count, "needs_intervention": bool(g.needs_intervention)}


def _task(t: CaseTask, state: str, names: dict) -> dict:
    return {"id": t.id, "grievance_id": t.grievance_id, "title": t.title, "department_id": t.department_id, "department": names.get(t.department_id), "state": state, "owner": t.owner,
            "officer": t.assigned_officer, "due_at": iso(t.due_at), "overdue": t.status not in tasks.FINISHED and t.due_at < utcnow(), "safety": bool(t.safety),
            "verification": t.verification, "level": t.escalation_level or 0, "completed_by": t.completed_by, "waiting_for": t.depends_on or []}


@router.get("")
def desk(db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    require_scope(who.sees_district or who.level in ("SUPERVISOR", "SENIOR"), "Only supervisors, senior officers and the coordination cell have this page", db=db, who=who, action="open the desk")
    now, names = utcnow(), {d.department_id: d.department_name for d in db.scalars(select(Department))}
    cats = {c.category_id: c for c in db.scalars(select(Category))}
    cases = list(db.scalars(select(Grievance).where(*lead_scope(who), Grievance.status.in_(OPEN_STATUSES)).order_by(Grievance.due_at)))
    q = select(CaseTask).join(Grievance, Grievance.id == CaseTask.grievance_id).where(Grievance.status.in_(OPEN_STATUSES), CaseTask.status != "CANCELLED").order_by(CaseTask.due_at)
    if not who.sees_district:
        q = q.where(CaseTask.department_id == who.department_id)
        if who.talukas:
            q = q.where(Grievance.taluka.in_(who.talukas))
    rows = [(t, tasks._state(db, t)) for t in db.scalars(q)]
    late = [g for g in cases if (d := escalation.current_deadline(g)) and d < now]
    out = {
        "scope": {"district": who.sees_district, "department_id": who.department_id, "department": names.get(who.department_id), "level": who.level, "role": who.role},
        "overdue_cases": [_case(g, cats, names) for g in late[:LIMIT]],
        "disputed_cases": [_case(g, cats, names) for g in cases if g.status == "REOPENED" or g.dispute_count][:LIMIT],
        "escalated_cases": [_case(g, cats, names) for g in cases if (g.escalation_level or 0) > 0 or g.needs_intervention][:LIMIT],
        "evidence_cases": [_case(g, cats, names) for g in cases if (g.evidence or {}).get("after") and not g.evidence.get("decision")][:LIMIT],
        "tasks_to_check": [_task(t, s, names) for t, s in rows if s == "DONE" and t.verification == "PENDING"][:LIMIT],
        "late_tasks": [_task(t, s, names) for t, s in rows if s != "DONE" and t.due_at < now][:LIMIT],
        "stopped_tasks": [_task(t, s, names) for t, s in rows if s == "STOPPED"][:LIMIT],
        "totals": {"open": len(cases), "overdue": len(late), "tasks_open": sum(s != "DONE" for _, s in rows), "tasks_blocked": sum(s == "BLOCKED" for _, s in rows)},
    }
    out["team"] = _team(db, who, cases, rows, now)
    if who.sees_district:
        out["shared_cases"] = _shared(db, cases, rows, cats, names)
        out["departments"] = _departments(db, cases, late, rows, names)
    return out


def _team(db: Session, who: Who, cases: list[Grievance], rows: list, now) -> list[dict]:
    """How much work each officer of the department has (the district sees the officers with open work)."""
    q = select(Officer).where(Officer.active.is_(True), Officer.role == "OFFICER").order_by(Officer.department_id, Officer.id)
    if not who.sees_district:
        q = q.where(Officer.department_id == who.department_id)
    n: dict[str, dict] = defaultdict(lambda: {"cases": 0, "tasks": 0, "late": 0})
    for g in cases:
        if g.assigned_officer:
            n[g.assigned_officer]["cases"] += 1
            n[g.assigned_officer]["late"] += bool((d := escalation.current_deadline(g)) and d < now)
    for t, s in rows:
        if t.assigned_officer and s != "DONE":
            n[t.assigned_officer]["tasks"] += 1
            n[t.assigned_officer]["late"] += t.due_at < now
    people = [{"username": o.username, "name": o.name, "level": o.level or "DUTY", "department_id": o.department_id, "talukas": o.talukas or [], **n[o.username]} for o in db.scalars(q)]
    return [p for p in people if not who.sees_district or p["cases"] or p["tasks"]]


def _shared(db: Session, cases: list[Grievance], rows: list, cats: dict, names: dict) -> list[dict]:
    """Complaints that need more than one department, with the state of every part."""
    by_case: dict[str, list] = defaultdict(list)
    for t, s in rows:
        by_case[t.grievance_id].append((t, s))
    out = []
    for g in cases:
        parts = by_case.get(g.id, [])
        if len({t.department_id for t, _ in parts} | {g.assigned_dept or g.policy_dept}) < 2:
            continue
        out.append({**_case(g, cats, names), "tasks": [_task(t, s, names) for t, s in sorted(parts, key=lambda x: x[0].id)]})
    return out[:LIMIT]


def _departments(db: Session, cases: list[Grievance], late: list[Grievance], rows: list, names: dict) -> list[dict]:
    lead = lambda g: g.assigned_dept or g.policy_dept  # noqa: E731
    n: dict[str, dict] = defaultdict(lambda: {"open": 0, "overdue": 0, "tasks_open": 0, "tasks_late": 0, "resolved": 0, "in_time": 0})
    for g in cases:
        n[lead(g)]["open"] += 1
    for g in late:
        n[lead(g)]["overdue"] += 1
    for t, s in rows:
        if s != "DONE":
            n[t.department_id]["tasks_open"] += 1
            n[t.department_id]["tasks_late"] += t.due_at < utcnow()
    done = select(Grievance.assigned_dept, func.count(), func.sum(Grievance.resolved_at <= Grievance.due_at)).where(Grievance.resolved_at.is_not(None)).group_by(Grievance.assigned_dept)
    for dept, total, ok in db.execute(done):
        n[dept] |= {"resolved": total, "in_time": int(ok or 0)}
    return [{"department_id": d, "department": name, **n[d]} for d, name in names.items() if any(n[d].values())]
