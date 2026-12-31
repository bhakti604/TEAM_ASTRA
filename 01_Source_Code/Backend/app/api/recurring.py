"""Recurring problems and preventive inspections."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.auth import require_officer
from app.api.grievances import _run
from app.db.models import Inspection
from app.db.session import get_db
from app.services.clean_json import CleanJSON
from app.services import hotspots
from app.services.access import case_grievance, Who
from app.services.audit_chain import append_audit

router = APIRouter(prefix="/api/recurring", tags=["recurring problems"], dependencies=[Depends(require_officer)], default_response_class=CleanJSON)


class DecisionIn(BaseModel):
    key: str = Field(max_length=160)
    approve: bool
    note: str = Field(default="", max_length=500)


class FindingIn(BaseModel):
    finding: str = Field(min_length=5, max_length=1000)


@router.get("")
def list_patterns(days: int = Query(365, ge=30, le=1095), category_id: str | None = None, taluka: str | None = None, db: Session = Depends(get_db),
                  who: Who = Depends(require_officer)):
    out = hotspots.patterns(db, days=days, category_id=category_id, taluka=taluka)
    if not who.sees_district:  # a department sees its own patterns, in its own talukas
        for k in ("recurring", "one_problem_many_reports"):
            out[k] = [p for p in out[k] if p["department_id"] == who.department_id and (not who.talukas or p["taluka"] in who.talukas)]
        out["areas"] = hotspots.areas(out["recurring"])
    return {**out, "areas": out["areas"][:30], "total": len(out["recurring"]), "recurring": out["recurring"][:60], "one_problem_many_reports": out["one_problem_many_reports"][:20]}


@router.get("/case/{gid}")
def case_recurrence(gid: str, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """The earlier, already repaired problems this complaint may belong to."""
    return hotspots.for_case(db, case_grievance(db, who, gid))


@router.post("/decision")
def decide(body: DecisionIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    if not body.approve and len(body.note.strip()) < 3:
        raise HTTPException(422, "Say why no inspection is needed")
    return _run(db, hotspots.decide, db, body.key, body.approve, body.note.strip(), who.username, None if who.sees_district else who.department_id)


@router.post("/inspections/{iid}/finding")
def finding(iid: int, body: FindingIn, db: Session = Depends(get_db), who: Who = Depends(require_officer)):
    """What the inspection really found. Only this, written by a person, counts as a cause."""
    i = db.scalar(select(Inspection).where(Inspection.id == iid))
    if i is None:
        raise HTTPException(404, "Inspection not found")
    if not who.sees_district and who.department_id != i.department_id:
        raise HTTPException(403, "This inspection belongs to another department")
    if i.status != "APPROVED":
        raise HTTPException(409, f"This inspection is {i.status.lower()}")
    i.status, i.finding = "DONE", body.finding.strip()
    append_audit(db, actor="HUMAN_OFFICER", agent=who.username, tool="inspection_finding", record_id=f"INSP-{i.id}", summary=f"Finding: {i.finding}"[:500])
    return hotspots._view(i)
