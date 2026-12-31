from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.api.auth import require_officer
from app.api.grievances import _run
from app.agents.duplicate import describe, relate
from app.db.models import Alert, Category, Department, Grievance, Incident, Support
from app.db.session import get_db
from app.services.access import case_grievance, lead_scope, Who, scope
from app.services import security
from app.services.audit_chain import append_audit
from app.services.clean_json import CleanJSON
from app.services.incidents import assign_all, decide, evidence, link, refresh_status, relations, resolve_all
from app.services.pii import mask_pii
from app.services.lifecycle import OPEN_STATUSES
from app.services.privacy import is_protected
from app.utils import iso

router = APIRouter(prefix="/api", tags=["incidents & alerts"], dependencies=[Depends(require_officer)], default_response_class=CleanJSON)


def _incident(db: Session, who: Who, incident_id: str) -> Incident:
    i = db.get(Incident, incident_id)
    if not i:
        raise HTTPException(404, f"Incident {incident_id} not found")
    if (mine := lead_scope(who)) and db.scalar(select(Grievance.id).where(Grievance.incident_id == incident_id, *mine).limit(1)) is None:
        security.denied(db, category="UNAUTHORIZED_ACCESS", actor="OFFICER", actor_ref=who.username, action=f"open group {incident_id}", reason="The group belongs to another department or taluka")
        raise HTTPException(403, "This group belongs to another department or taluka")
    return i


def _reports(rows: list[Grievance]) -> int | None:
    """How many different people. Counted by the masked reference, so nobody is named."""
    return len({g.citizen_ref for g in rows}) if rows else None


def _summary(db: Session, i: Incident, rows: list[Grievance]) -> dict:
    cat = db.get(Category, i.category_id)
    masked = bool(cat and cat.identity_hiding) or any(is_protected(g, cat) for g in rows)
    dept = next((g.assigned_dept or g.policy_dept for g in rows if g.assigned_dept or g.policy_dept), cat.responsible_department_id if cat else None)
    d = db.get(Department, dept) if dept else None
    return {"id": i.id, "category_id": i.category_id, "subcategory": cat.subcategory if cat else None, "taluka": i.taluka, "locality": None if masked else i.locality,
            "status": i.status, "confirmed_by_officer": i.confirmed_by_officer, "member_count": i.member_count, "created_at": iso(i.created_at),
            "description": None if masked else i.description, "department_id": dept, "department": d.department_name if d else None,
            "distinct_reports": None if masked else _reports(rows), "first_reported": iso(rows[0].created_at) if rows else None, "latest_reported": iso(rows[-1].created_at) if rows else None,
            "root_cause": None if masked else i.root_cause, "actions": i.actions or [], "explanation": None if masked else i.explanation, "recurs_from": i.recurs_from,
            "review": "CONFIRMED" if i.confirmed_by_officer else "SPLIT" if i.status == "SPLIT" else "WAITING"}


@router.get("/incidents")
def list_incidents(status: str | None = None, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    q = select(Incident).order_by(Incident.created_at.desc())
    if mine := lead_scope(who):
        q = q.where(Incident.id.in_(select(Grievance.incident_id).where(*mine)))
    if status:
        q = q.where(Incident.status == status)
    members: dict[str, list[Grievance]] = {}
    for g in db.scalars(select(Grievance).where(*lead_scope(who), Grievance.incident_id.is_not(None)).order_by(Grievance.created_at)):
        members.setdefault(g.incident_id, []).append(g)
    return [{**_summary(db, i, rows := members.get(i.id, [])), "priority": max((g.priority_score or 0 for g in rows if g.status in OPEN_STATUSES), default=None)} for i in db.scalars(q)]


@router.get("/incidents/{incident_id}")
def get_incident(incident_id: str, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    i = _incident(db, who, incident_id)
    rows = list(db.scalars(select(Grievance).where(Grievance.incident_id == incident_id, *lead_scope(who)).order_by(Grievance.created_at)))
    cat = db.get(Category, i.category_id)
    from app.services.similarity import read

    return {**_summary(db, i, rows), "members": [g.id for g in rows], "evidence": evidence(db, [g for g in rows if not is_protected(g, cat)]),
            "member_details": [{"id": g.id, "status": g.status, "assigned_dept": g.assigned_dept, "created_at": iso(g.created_at),
                                "summary": None if is_protected(g, cat) else (g.description or g.raw_text)[:160],
                                "work": [] if is_protected(g, cat) else read(g.id, g.raw_text).actions, "citizen_ref": g.citizen_ref} for g in rows]}


@router.get("/grouping/suggestions")
def grouping_suggestions(db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """Pairs that may be one incident and wait for an officer. Only cases this officer leads, on both sides."""
    mine = {g.id: g for g in db.scalars(select(Grievance).where(*lead_scope(who), Grievance.status.in_(OPEN_STATUSES)))}
    out, seen = [], set()
    for g in sorted(mine.values(), key=lambda x: x.created_at, reverse=True):
        for s in g.duplicate_suggestions or []:
            o = mine.get(s["grievance_id"])
            pair = frozenset((g.id, s["grievance_id"]))
            cats = [db.get(Category, x.category_id) if x and x.category_id else None for x in (g, o)]
            if o is None or pair in seen or (g.incident_id and g.incident_id == o.incident_id) or is_protected(g, cats[0]) or is_protected(o, cats[1]):
                continue
            seen.add(pair)
            out.append({"a": _side(g), "b": _side(o), "explanation": s.get("explanation"), "reasons": s.get("reasons") or [], "against": s.get("against") or [], "unknown": s.get("unknown") or [],
                        "photos": s.get("photos"), "evidence": evidence(db, [g, o]), "asked": any(r["kind"] == "INFO_ASKED" and r["other_id"] == o.id for r in relations(db, g.id))})
    return out[:50]


def _side(g: Grievance) -> dict:
    return {"id": g.id, "summary": (g.description or g.raw_text)[:200], "taluka": g.taluka, "locality": g.locality, "incident_id": g.incident_id, "created_at": iso(g.created_at)}


class GroupingIn(BaseModel):
    grievance_id: str
    other_id: str
    decision: Literal["GROUP", "SEPARATE", "RELATED", "ASK"]
    note: str = Field(default="", max_length=500)


@router.post("/grouping/decision")
def grouping_decision(body: GroupingIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    return _run(db, decide, db, who, case_grievance(db, who, body.grievance_id), case_grievance(db, who, body.other_id), body.decision, mask_pii(body.note.strip())[0])


@router.get("/grievances/{gid}/relations")
def case_relations(gid: str, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """Decisions about this complaint and others, only as far as this officer may open the other one."""
    case_grievance(db, who, gid)
    rows = relations(db, gid)
    mine = set(db.scalars(select(Grievance.id).where(*lead_scope(who), Grievance.id.in_([r["other_id"] for r in rows]))))
    notes = [{"text": x.text, "at": iso(x.at)} for x in db.scalars(select(Support).where(Support.grievance_id == gid).order_by(Support.id))]
    return {"relations": [r for r in rows if r["other_id"] in mine], "supporting": notes}


class ActionIn(BaseModel):
    action: str = Field(min_length=4, max_length=120)


@router.post("/incidents/{incident_id}/actions")
def add_action(incident_id: str, body: ActionIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """Work that no citizen mentioned but that belongs to this incident. It must be confirmed before the group can be resolved."""
    i, text = _incident(db, who, incident_id), mask_pii(" ".join(body.action.split()))[0]
    if text not in (i.actions or []):
        i.actions = [*(i.actions or []), text]
        append_audit(db, actor="HUMAN_OFFICER", agent=who.username, tool="add_group_action", record_id=i.id, summary=f"{who.username} added work to {i.id}: {text}")
    return {"id": i.id, "actions": i.actions}


class OfficerIn(BaseModel):
    officer_id: str | None = Field(default=None, max_length=60)  # ignored: taken from the session


class SplitIn(OfficerIn):
    grievance_id: str


@router.post("/incidents/{incident_id}/confirm")
def confirm_incident(incident_id: str, body: OfficerIn | None = None, db: Session = Depends(get_db),
                     who: Who = Depends(require_officer)):
    """Officer confirms the AI's duplicate grouping."""
    i = _incident(db, who, incident_id)
    if i.status == "SPLIT":
        raise HTTPException(409, "This group was split")
    i.status, i.confirmed_by_officer = "CONFIRMED", True
    refresh_status(db, incident_id)
    append_audit(db, actor="HUMAN_OFFICER", agent=who.username, tool="confirm_incident", record_id=incident_id,
                 summary=f"Officer {who.username} confirmed incident {incident_id} ({i.member_count} members)")
    return {"id": i.id, "status": i.status, "member_count": i.member_count}


@router.post("/incidents/{incident_id}/split")
def split_incident(incident_id: str, body: SplitIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """Officer removes a grievance the AI wrongly grouped. The grievance keeps everything else."""
    i = _incident(db, who, incident_id)
    g = case_grievance(db, who, body.grievance_id)
    if g.incident_id != incident_id:
        raise HTTPException(404, f"{body.grievance_id} is not in incident {incident_id}")
    g.incident_id = None
    db.flush()
    i.member_count = len(db.scalars(select(Grievance.id).where(Grievance.incident_id == incident_id)).all())
    rest = list(db.scalars(select(Grievance).where(Grievance.incident_id == incident_id)))
    for o in rest:  # the system must not put them together again
        relate(db, g.id, o.id, "SEPARATE", who.username, f"Split out of {incident_id}")
    if i.member_count <= 1:
        i.status = "SPLIT"
    else:
        describe(db, i)
    append_audit(db, actor="HUMAN_OFFICER", agent=who.username, tool="split_incident", record_id=body.grievance_id,
                 summary=f"Officer {who.username} removed {body.grievance_id} from {incident_id}")
    return {"id": i.id, "status": i.status, "member_count": i.member_count}


class GroupAssignIn(BaseModel):
    department_id: str


class GroupResolveIn(BaseModel):
    resolution: str = Field(min_length=2, max_length=1000)
    checked: list[str] = Field(default_factory=list, max_length=30)  # the group's actions that are really finished


class LinkIn(BaseModel):
    grievance_id: str
    other_id: str


@router.post("/incidents/{incident_id}/assign")
def assign_incident(incident_id: str, body: GroupAssignIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """Assign every open complaint of a confirmed group. Each citizen is told about their own complaint."""
    return _run(db, assign_all, db, who, _incident(db, who, incident_id), body.department_id)


@router.post("/incidents/{incident_id}/resolve")
def resolve_incident(incident_id: str, body: GroupResolveIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """Resolve every open complaint of a confirmed group. Each citizen is asked to confirm or dispute; none is closed."""
    return _run(db, resolve_all, db, who, _incident(db, who, incident_id), body.resolution.strip(), body.checked)


@router.post("/incident-links", status_code=201)
def link_duplicates(body: LinkIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """Accept a suggested duplicate."""
    i = _run(db, link, db, who, case_grievance(db, who, body.grievance_id), case_grievance(db, who, body.other_id))
    return {"id": i.id, "status": i.status, "member_count": i.member_count}


def _task_alerts(who: Who):
    """In a case led by somebody else, a department hears only about its own tasks."""
    return and_(or_(Alert.type.like("TASK_%"), Alert.type == "HANDOFF_LOOP"), Alert.message.contains(f"({who.department_id})"),
                Alert.grievance_id.in_(select(Grievance.id).where(*scope(who))))


@router.get("/alerts")
def list_alerts(acknowledged: bool | None = None, type: str | None = None,
                limit: int = Query(200, le=1000), db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    q = select(Alert).order_by(Alert.id.desc())
    if mine := lead_scope(who):
        q = q.where(or_(Alert.grievance_id.in_(select(Grievance.id).where(*mine)), _task_alerts(who)))
    if acknowledged is not None:
        q = q.where(Alert.acknowledged == acknowledged)
    if type:
        q = q.where(Alert.type == type)
    return [{"id": a.id, "type": a.type, "grievance_id": a.grievance_id, "incident_id": a.incident_id,
             "risk": a.risk, "message": a.message, "explanation": a.explanation, "acknowledged": a.acknowledged,
             "created_at": iso(a.created_at)}
            for a in db.scalars(q.limit(limit))]


@router.patch("/alerts/{alert_id}/ack")
def ack_alert(alert_id: int, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    a = db.get(Alert, alert_id)
    if not a:
        raise HTTPException(404, f"Alert {alert_id} not found")
    if a.grievance_id:
        if db.scalar(select(Alert.id).where(Alert.id == a.id, _task_alerts(who))) is None:
            case_grievance(db, who, a.grievance_id)
    a.acknowledged = True
    append_audit(db, actor="HUMAN_OFFICER", agent=who.username, tool="acknowledge_alert", record_id=a.grievance_id,
                 summary=f"{who.username} acknowledged alert {a.id} ({a.type})")
    return {"id": a.id, "acknowledged": True}
