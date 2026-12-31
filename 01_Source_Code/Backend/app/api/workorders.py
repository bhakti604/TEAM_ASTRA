"""Work orders: created by the Action agent (AUTO path) or an officer, then accepted, completed or failed here."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.auth import require_officer
from app.api.grievances import _actor, _run
from app.api.schemas import WorkOrderIn
from app.db.models import Category, Grievance, WorkOrder
from app.db.session import get_db
from app.services.access import case_grievance, lead_scope, Who
from app.services.actions import Actor, complete_work_order
from app.services.actions import create_work_order as create_wo
from app.services.audit_chain import append_audit
from app.services.authorize import officer_may
from app.services.clean_json import CleanJSON
from app.services.privacy import hides_place
from app.utils import iso

router = APIRouter(prefix="/api/work-orders", tags=["work-orders"], dependencies=[Depends(require_officer)], default_response_class=CleanJSON)
OPEN = {"CREATED", "SENT", "SEND_FAILED", "ACCEPTED"}


def wo_dict(w: WorkOrder, g: Grievance | None = None, cat: Category | None = None) -> dict:
    out = {"id": w.id, "grievance_id": w.grievance_id, "department_id": w.department_id, "webhook_id": w.webhook_id,
           "title": w.title, "instructions": w.instructions, "checklist": (w.payload or {}).get("checklist") or [],
           "estimated_days": w.estimated_days, "drafted_by": w.drafted_by, "payload": w.payload, "response": w.response,
           "status": w.status, "open": w.status in OPEN, "created_at": iso(w.created_at), "completed_at": iso(w.completed_at),
           "completion_note": w.completion_note, "completed_by": w.completed_by}
    if g is not None:
        out |= {"grievance_status": g.status, "taluka": g.taluka, "locality": None if hides_place(g, cat) else g.locality,
                "category": cat.subcategory if cat else None, "priority_score": g.priority_score, "due_at": iso(g.due_at),
                "incident_id": g.incident_id, "assignee": g.assignee}
    return out


def _load(db: Session, who: Who, wo_id: str, write: bool = False) -> tuple[WorkOrder, Grievance]:
    w = db.get(WorkOrder, wo_id)
    if w is None:
        raise HTTPException(404, f"Work order {wo_id} not found")
    return w, officer_may(db, who, "update_work_order", w.grievance_id) if write else case_grievance(db, who, w.grievance_id)


@router.post("", status_code=201)
def create_work_order(body: WorkOrderIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """Create a work order and send it to the department (officer or agent). One open work order per case."""
    g = officer_may(db, who, "create_work_order", body.grievance_id)
    if db.scalar(select(WorkOrder.id).where(WorkOrder.grievance_id == g.id, WorkOrder.status.in_(OPEN))):
        raise HTTPException(409, f"{g.id} already has an open work order")
    if g.status in ("RESOLVED", "CLOSED"):
        raise HTTPException(409, f"{g.id} is already {g.status.lower()}")
    cat = db.get(Category, g.category_id) if g.category_id else None
    draft = {"title": body.title or (cat.subcategory if cat else "Work order"), "drafted_by": who.username, "checklist": body.checklist}
    wo = _run(db, create_wo, db, g, _actor(db, body, who, g), details=body.details, department_id=body.department_id, draft=draft)
    return wo_dict(wo, g, cat)


@router.get("")
def list_work_orders(grievance_id: str | None = None, status: str | None = None, open_only: bool = False,
                     db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    q = select(WorkOrder, Grievance).join(Grievance, Grievance.id == WorkOrder.grievance_id).where(*lead_scope(who))
    if grievance_id:
        inc = db.scalar(select(Grievance.incident_id).where(Grievance.id == grievance_id))
        # an order of the same incident covers this complaint as well (agents/action.py); its row says which complaint it was issued for
        shared = select(WorkOrder.id).join(Grievance, Grievance.id == WorkOrder.grievance_id).where(Grievance.incident_id == inc, WorkOrder.instructions.contains(f"({grievance_id})"))
        q = q.where((WorkOrder.grievance_id == grievance_id) | WorkOrder.id.in_(shared)) if inc else q.where(WorkOrder.grievance_id == grievance_id)
    if status:
        q = q.where(WorkOrder.status == status)
    if open_only:
        q = q.where(WorkOrder.status.in_(OPEN))
    cats = {c.category_id: c for c in db.scalars(select(Category))}
    return [wo_dict(w, g, cats.get(g.category_id)) for w, g in db.execute(q.order_by(WorkOrder.id.desc()).limit(300))]


@router.get("/{wo_id}")
def read_work_order(wo_id: str, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    w, g = _load(db, who, wo_id)
    return wo_dict(w, g, db.get(Category, g.category_id) if g.category_id else None)


class WorkOrderStatusIn(BaseModel):
    status: Literal["ACCEPTED", "COMPLETED", "FAILED"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _explain(self):
        if self.status != "ACCEPTED" and len((self.note or "").strip()) < 2:
            raise ValueError("Say what was done, or why it could not be done")
        return self


@router.patch("/{wo_id}")
def update_work_order(wo_id: str, body: WorkOrderStatusIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """ACCEPTED: the team has started. COMPLETED: the case becomes RESOLVED and the citizen is asked to confirm.
    FAILED: the case goes back to an officer."""
    w, g = _load(db, who, wo_id, write=True)
    if w.status not in OPEN:
        raise HTTPException(409, f"{w.id} is already {w.status.lower()}")
    if body.status == "ACCEPTED":
        w.status = "ACCEPTED"
        append_audit(db, actor="HUMAN_OFFICER", agent=who.username, tool="accept_work_order", record_id=g.id, trace_id=g.trace_id,
                     summary=f"{w.id} accepted by {who.username}")
        outcome = "accepted"
    else:
        actor = Actor(actor="HUMAN_OFFICER", officer_id=who.username, trace_id=g.trace_id, reason=f"{w.id} {body.status.lower()}")
        outcome = _run(db, complete_work_order, db, w, success=body.status == "COMPLETED", note=body.note.strip(), actor=actor)["outcome"]
    return {**wo_dict(w, g, db.get(Category, g.category_id) if g.category_id else None), "outcome": outcome}
