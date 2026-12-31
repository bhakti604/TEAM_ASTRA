"""Department tasks inside one grievance, and who may act on them."""
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import photos
from app.api.auth import require_officer
from app.api.grievances import _run
from app.db.models import CaseTask, Category, Grievance
from app.db.session import get_db
from app.services import security, tasks
from app.services.access import Who, is_lead, lead_grievance, require_scope, scope, scoped_grievance
from app.services.clean_json import CleanJSON
from app.services.privacy import hides_place, topics_of

router = APIRouter(prefix="/api", tags=["tasks"], dependencies=[Depends(require_officer)], default_response_class=CleanJSON)


class TaskIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    department_id: str
    depends_on: list[int | str] = Field(default=[], max_length=10)
    mandatory: bool = True
    due_days: int | None = Field(default=None, ge=1, le=365)
    description: str | None = Field(default=None, max_length=1000)  # empty = work and place, made by rule
    priority: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] | None = None
    safety: bool = False


class PlanIn(BaseModel):
    tasks: list[TaskIn] = Field(min_length=1, max_length=10)


class TaskUpdateIn(BaseModel):
    action: Literal["start", "progress", "complete", "cancel"]
    note: str = Field(default="", max_length=1000)
    safety_clear: bool = False  # safety work: "the place is safe, others may start"

    @model_validator(mode="after")
    def _explain(self):
        if self.action != "start" and len(self.note.strip()) < 3:
            raise ValueError("Write a short note: what was done, or why it is cancelled")
        return self


class VerifyIn(BaseModel):
    ok: bool
    note: str = Field(min_length=3, max_length=500)


class ReassignIn(BaseModel):
    officer: str = Field(min_length=1, max_length=60)
    reason: str = Field(min_length=3, max_length=500)


class TextIn(BaseModel):
    text: str = Field(min_length=3, max_length=1000)


class AssistIn(BaseModel):
    department_id: str
    title: str = Field(min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    due_days: int | None = Field(default=None, ge=1, le=365)
    blocking: bool = True


class TransferIn(BaseModel):
    department_id: str
    reason: str = Field(min_length=3, max_length=500)


def _task(db: Session, who: Who, tid: str) -> CaseTask:
    t = db.get(CaseTask, tid)
    if t is None:
        raise HTTPException(404, f"Task {tid} not found")
    scoped_grievance(db, who, t.grievance_id)
    return t


def _mine(db: Session, who: Who, t: CaseTask) -> None:
    if not (who.sees_district or who.department_id == t.department_id):
        security.denied(db, category="UNAUTHORIZED_ACCESS", actor="OFFICER", actor_ref=who.username, action=f"change task {t.id}", reason=f"The task belongs to {t.department_id}", g=db.get(Grievance, t.grievance_id))
        raise HTTPException(403, f"{t.id} belongs to {t.department_id}")
    if who.level == "DUTY" and not who.sees_district and t.assigned_officer not in (None, who.username):
        security.denied(db, category="UNAUTHORIZED_ACCESS", actor="OFFICER", actor_ref=who.username, action=f"change task {t.id}", reason="The task is assigned to a colleague", g=db.get(Grievance, t.grievance_id))
        raise HTTPException(403, f"{t.id} is assigned to a colleague. Your supervisor can give it to you")


def _above(db: Session, who: Who, t: CaseTask, action: str) -> None:
    """Supervisor or senior officer of the task's department, the coordination cell, or an administrator. Never the machine token."""
    ok = not who.service and (who.sees_district or (who.department_id == t.department_id and who.level in ("SUPERVISOR", "SENIOR")))
    require_scope(ok, f"Only a supervisor of {t.department_id} can {action}", db=db, who=who, action=f"{action} ({t.id})", g=db.get(Grievance, t.grievance_id))


@router.get("/tasks")
def my_tasks(open_only: bool = True, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    q = select(CaseTask, Grievance).join(Grievance, Grievance.id == CaseTask.grievance_id).where(*scope(who))
    if not who.sees_district:
        q = q.where(CaseTask.department_id == who.department_id)
    if open_only:
        q = q.where(CaseTask.status.not_in(tasks.FINISHED))
    cats = {c.category_id: c for c in db.scalars(select(Category))}
    return [{**tasks.view(db, t), "taluka": g.taluka, "locality": None if hides_place(g, cats.get(g.category_id)) else g.locality,
             "category": cats[g.category_id].subcategory if g.category_id in cats and not topics_of(g) and not cats[g.category_id].sensitive else None} for t, g in db.execute(q.order_by(CaseTask.due_at).limit(300))]


OTHER = ("id", "grievance_id", "title", "department_id", "department", "owner", "status", "state", "depends_on", "waiting_for", "waiting", "mandatory", "due_at", "overdue", "completed_at",
         "priority", "safety", "verification", "verified_by", "verified_at", "completed_by", "escalation_level", "escalation_due_at", "created_at", "updated_at", "created_by", "progress",
         "loop_stopped", "assigned_officer")


@router.get("/grievances/{gid}/tasks")
def case_tasks(gid: str, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    g = scoped_grievance(db, who, gid)
    rows = [tasks.view(db, t) for t in tasks._for_case(db, gid)]
    if not is_lead(db, who, g):  # their own tasks in full; of the others only what they need to plan their work
        rows = [r if r["department_id"] == who.department_id else
                {**{k: r[k] for k in OTHER}, "description": None, "progress_note": None, "transfers": [], "updates": []} for r in rows]
        return {"tasks": rows, "suggested": [], "open_mandatory": len(tasks.open_mandatory(db, gid))}
    return {"tasks": rows, "suggested": [] if rows else tasks.suggest_plan(db, g), "open_mandatory": len(tasks.open_mandatory(db, gid))}


@router.post("/grievances/{gid}/tasks", status_code=201)
def add_tasks(gid: str, body: PlanIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    g = lead_grievance(db, who, gid)
    made = _run(db, tasks.create_plan, db, g, [t.model_dump() for t in body.tasks], who.username)
    return [tasks.view(db, t) for t in made]


@router.patch("/tasks/{tid}")
def update_task(tid: str, body: TaskUpdateIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    t = _task(db, who, tid)
    if body.action == "cancel":  # the case owner decides what is needed, not the department that should do it
        lead_grievance(db, who, t.grievance_id)
    else:
        _mine(db, who, t)
    ready = _run(db, tasks.update, db, t, body.action, body.note, who.username,
                 worker=who.name if who.department_id == t.department_id else None, safety_clear=body.safety_clear)
    return {**tasks.view(db, t), "now_ready": ready}


@router.post("/tasks/{tid}/transfer")
def transfer_task(tid: str, body: TransferIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """Hand a task to another department. A loop without progress is refused (409) and goes to a senior officer."""
    t = _task(db, who, tid)
    _mine(db, who, t)
    return tasks.view(db, _run(db, tasks.transfer, db, t, body.department_id, body.reason, who.username, senior=who.is_senior))


@router.get("/tasks/{tid}")
def read_task(tid: str, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    t = _task(db, who, tid)
    if not is_lead(db, who, db.get(Grievance, t.grievance_id)):
        _mine_to_read(db, who, t)
    return tasks.view(db, t)


def _mine_to_read(db: Session, who: Who, t: CaseTask) -> None:
    require_scope(who.sees_district or who.department_id == t.department_id, f"{t.id} belongs to {t.department_id}", db=db, who=who, action=f"read task {t.id}", g=db.get(Grievance, t.grievance_id))


@router.post("/tasks/{tid}/verify")
def verify_task(tid: str, body: VerifyIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    t = _task(db, who, tid)
    _above(db, who, t, "check finished work")
    back = _run(db, tasks.verify, db, t, body.ok, body.note, who.username)
    return {**tasks.view(db, t), "waits_again": back}


@router.post("/tasks/{tid}/reassign")
def reassign_task(tid: str, body: ReassignIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    t = _task(db, who, tid)
    _above(db, who, t, "give a task to another officer")
    return tasks.view(db, _run(db, tasks.reassign, db, t, body.officer.strip().lower(), body.reason, who.username))


@router.post("/tasks/{tid}/clarify")
def clarify(tid: str, body: TextIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """A question to the department that leads the case. The case itself stays closed to the asking department."""
    t = _task(db, who, tid)
    _mine(db, who, t)
    _run(db, tasks.ask, db, t, body.text, who.username)
    return tasks.view(db, t)


@router.post("/tasks/{tid}/answer")
def answer(tid: str, body: TextIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    t = _task(db, who, tid)
    lead_grievance(db, who, t.grievance_id)
    _run(db, tasks.ask, db, t, body.text, who.username, answer=True)
    return tasks.view(db, t)


@router.post("/tasks/{tid}/assist", status_code=201)
def request_help(tid: str, body: AssistIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    t = _task(db, who, tid)
    _mine(db, who, t)
    new = _run(db, tasks.assist, db, t, body.model_dump(exclude={"blocking"}), body.blocking, who.username)
    return {"task": tasks.view(db, t), "created": new.id}


@router.post("/tasks/{tid}/photos", status_code=201)
async def task_photo(tid: str, file: UploadFile = File(...), db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """Proof for one department's task. It is compared with every other photo, so a reused picture is noticed."""
    t = _task(db, who, tid)
    _mine(db, who, t)
    return photos.add_for_task(db, t, await file.read(photos.MAX_BYTES + 1), who.username)
