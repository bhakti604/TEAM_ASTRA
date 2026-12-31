"""Officer accounts (administrators only), and the list used when assigning a case."""
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.auth import require_admin, require_officer
from app.config import settings
from app.db.models import CaseTask, Department, Grievance, Officer
from app.db.session import get_db
from app.services.access import Who
from app.services.audit_chain import append_audit
from app.services.geo import TALUKA_COORDS
from app.services.lifecycle import OPEN_STATUSES
from app.services.passwords import hash_password
from app.utils import iso, utcnow

router = APIRouter(prefix="/api/officers", tags=["officers"])


class OfficerIn(BaseModel):
    username: str = Field(min_length=3, max_length=40)
    name: str = Field(min_length=2, max_length=80)
    role: str = Field(default="OFFICER", pattern="^(OFFICER|ADMIN)$")
    department_id: str | None = None
    talukas: list[str] = []
    level: str = Field(default="DUTY", pattern="^(DUTY|SUPERVISOR|SENIOR)$")
    password: str = Field(min_length=12, max_length=128)

    @field_validator("username")
    @classmethod
    def _user(cls, v: str) -> str:
        v = v.strip().lower()
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{2,39}", v):
            raise ValueError("Use 3-40 letters, digits, dot, dash or underscore")
        return v


class OfficerPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    department_id: str | None = None
    talukas: list[str] | None = None
    level: str | None = Field(default=None, pattern="^(DUTY|SUPERVISOR|SENIOR)$")
    active: bool | None = None
    can_view_identity: bool | None = None  # may open protected identities in the cases they lead
    password: str | None = Field(default=None, min_length=12, max_length=128)


def _view(o: Officer) -> dict:
    return {"username": o.username, "name": o.name, "role": o.role, "department_id": o.department_id,
            "talukas": o.talukas or [], "level": o.level or "DUTY", "active": o.active, "last_login_at": iso(o.last_login_at), "can_view_identity": bool(o.can_view_identity)}


def _check(db: Session, role: str, department_id: str | None, talukas: list[str]) -> None:
    if role == "OFFICER" and not department_id:
        raise HTTPException(422, "An officer needs a department")
    if department_id and db.get(Department, department_id) is None:
        raise HTTPException(422, f"Unknown department {department_id}")
    if bad := [t for t in talukas if t not in TALUKA_COORDS]:
        raise HTTPException(422, f"Unknown taluka: {', '.join(bad)}")


@router.get("")
def list_officers(department_id: str | None = None, who: Who = Depends(require_officer), db: Session = Depends(get_db)):
    """Administrators see everyone; an officer sees active colleagues of their own department (for assignment)."""
    q = select(Officer).order_by(Officer.department_id, Officer.name)
    if not who.is_admin:
        q = q.where(Officer.active.is_(True))
        if not who.sees_district:
            q = q.where(Officer.department_id == who.department_id)
    if department_id:
        q = q.where(Officer.department_id == department_id)
    rows = [_view(o) for o in db.scalars(q)]
    if who.is_admin:  # open work by name
        cases = dict(db.execute(select(Grievance.assigned_officer, func.count()).where(Grievance.status.in_(OPEN_STATUSES), Grievance.assigned_officer.is_not(None)).group_by(Grievance.assigned_officer)).all())
        work = dict(db.execute(select(CaseTask.assigned_officer, func.count()).join(Grievance, Grievance.id == CaseTask.grievance_id).where(
            CaseTask.status.not_in(("DONE", "CANCELLED")), Grievance.status.in_(OPEN_STATUSES), CaseTask.assigned_officer.is_not(None)).group_by(CaseTask.assigned_officer)).all())
        for r in rows:
            r["open_cases"], r["open_tasks"] = cases.get(r["username"], 0), work.get(r["username"], 0)
    return rows


@router.get("/coverage")
def coverage(who: Who = Depends(require_admin), db: Session = Depends(get_db)):
    """Every department with its officers per level. The departments themselves come from the active policy files."""
    n: dict[tuple, int] = {}
    for o in db.scalars(select(Officer).where(Officer.active.is_(True), Officer.role == "OFFICER")):
        n[(o.department_id, o.level or "DUTY")] = n.get((o.department_id, o.level or "DUTY"), 0) + 1
    lead = func.coalesce(Grievance.assigned_dept, Grievance.policy_dept)
    cases = dict(db.execute(select(lead, func.count()).where(Grievance.status.in_(OPEN_STATUSES)).group_by(lead)).all())
    late = dict(db.execute(select(lead, func.count()).where(Grievance.status.in_(OPEN_STATUSES), Grievance.due_at < utcnow()).group_by(lead)).all())
    work = dict(db.execute(select(CaseTask.department_id, func.count()).join(Grievance, Grievance.id == CaseTask.grievance_id).where(
        CaseTask.status.not_in(("DONE", "CANCELLED")), Grievance.status.in_(OPEN_STATUSES)).group_by(CaseTask.department_id)).all())
    return [{"department_id": d.department_id, "department": d.department_name, "open_cases": cases.get(d.department_id, 0), "overdue": late.get(d.department_id, 0), "open_tasks": work.get(d.department_id, 0), **{lv.lower(): n.get((d.department_id, lv), 0) for lv in ("DUTY", "SUPERVISOR", "SENIOR")}}
            for d in db.scalars(select(Department).order_by(Department.department_id))]


@router.post("", status_code=201)
def create_officer(body: OfficerIn, who: Who = Depends(require_admin), db: Session = Depends(get_db)):
    if body.username == settings.admin_username.lower() or db.scalar(select(Officer.id).where(Officer.username == body.username)):
        raise HTTPException(409, "This username is taken")
    _check(db, body.role, body.department_id, body.talukas)
    o = Officer(username=body.username, name=" ".join(body.name.split()), role=body.role, department_id=body.department_id,
                talukas=body.talukas, level=body.level, password_hash=hash_password(body.password))
    db.add(o)
    append_audit(db, actor="HUMAN_OFFICER", agent=who.username, tool="create_officer",
                 summary=f"Account {o.username} created ({o.role}, {o.department_id or 'district'})")
    return _view(o)


@router.patch("/{username}")
def update_officer(username: str, body: OfficerPatch, who: Who = Depends(require_admin), db: Session = Depends(get_db)):
    o = db.scalar(select(Officer).where(Officer.username == username.lower()))
    if o is None:
        raise HTTPException(404, "No such officer")
    if body.active is False and o.username == who.username:
        raise HTTPException(409, "You cannot deactivate your own account")
    if body.can_view_identity and (o.username == who.username or o.role == "ADMIN"):
        raise HTTPException(409, "This permission is for officers who lead cases. An administrator does not get it, and nobody can give it to themselves")
    _check(db, o.role, body.department_id or o.department_id, body.talukas or [])
    changed = []
    for f in ("name", "department_id", "talukas", "level", "active", "can_view_identity"):
        v = getattr(body, f)
        if v is not None and v != getattr(o, f):
            setattr(o, f, v)
            changed.append(f)
    if body.password:
        o.password_hash = hash_password(body.password)
        changed.append("password")
    append_audit(db, actor="HUMAN_OFFICER", agent=who.username, tool="update_officer",
                 summary=f"Account {o.username} changed: {', '.join(changed) or 'nothing'}")
    return _view(o)
