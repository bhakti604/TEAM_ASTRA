"""Complaint photos. Upload: JPEG, PNG or WebP up to 6 MB. The image is decoded and written again as a JPEG (max 1600 px),
which removes GPS / camera metadata and anything hidden in the file. The time is read for the evidence check (services/evidence.py).
The position inside a citizen's photo is used only when the citizen agreed (use_location); otherwise it is thrown away unread. The app
already removes it on the phone in that case. Officers' photos are proof of work, so their position is always read. Photos are private: only the citizen who filed
the complaint and officers who may see the case can open them; there is no public URL."""
import hashlib
import io
import logging
import secrets
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents import duplicate
from app.api.auth import Filer, owned_grievance, require_filer, require_officer
from app.config import settings
from app.db.models import Alert, CaseEvent, CaseLocation, CaseTask, Category, Grievance, Photo, TaskUpdate
from app.db.session import get_db
from app.services.clean_json import CleanJSON
from app.services import evidence, place, policy, privacy, scene, vault
from app.services.access import Who, case_grievance, is_lead, lead_grievance, require_scope, scoped_grievance
from app.services.actions import Actor, alert_department
from app.services.audit_chain import append_audit
from app.services.pii import mask_pii
from app.services.ratelimit import limit
from app.utils import iso, utcnow

router = APIRouter(prefix="/api", tags=["photos"], default_response_class=CleanJSON)
MAX_BYTES, MAX_PIXELS, MAX_SIDE, MAX_PER_CASE = 6 * 1024 * 1024, 40_000_000, 1600, 4


def _store(data: bytes, pid: str | None = None) -> tuple[str, int, dict]:
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "The photo is larger than 6 MB")
    try:
        img = Image.open(io.BytesIO(data))
        if img.format not in ("JPEG", "PNG", "WEBP"):
            raise HTTPException(415, "Please send a JPEG, PNG or WebP photo")
        if img.width * img.height > MAX_PIXELS:
            raise HTTPException(413, "The photo has too many pixels")
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((MAX_SIDE, MAX_SIDE))
        out = io.BytesIO()
        img.save(out, "JPEG", quality=82)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(415, "This file is not a readable photo")
    pid = pid or secrets.token_hex(16)
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    (settings.upload_dir / f"{pid}.jpg").write_bytes(out.getvalue())
    return pid, out.tell(), {**evidence.read_metadata(data), **evidence.measure(img)}


def _without_gps(data: bytes) -> bytes:
    """The same picture without a position, for the encrypted original of somebody who did not agree to share it."""
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    out = io.BytesIO()
    img.save(out, "JPEG", quality=95)
    return out.getvalue()


def _add(db: Session, g: Grievance, data: bytes, *, kind: str, by: str, citizen: bool = False, task: CaseTask | None = None, use_location: bool = False, key: str | None = None) -> dict:
    fixed = hashlib.sha256(f"{g.id}:{key}".encode()).hexdigest()[:32] if key else None
    if fixed and db.get(Photo, fixed):  # sent again because the first reply was lost
        return {"id": fixed, "kind": kind}
    if (db.scalar(select(func.count()).select_from(Photo).where(Photo.grievance_id == g.id, Photo.kind == kind, Photo.task_id == (task.id if task else None))) or 0) >= MAX_PER_CASE:
        raise HTTPException(409, f"At most {MAX_PER_CASE} photos per complaint")
    pid, size, facts = _store(data, fixed)
    original = False
    if citizen and g.privacy_mode == privacy.ANONYMOUS:  # where and when the phone was is exactly what must not be kept
        facts |= {"taken_at": None, "lat": None, "lng": None}
    elif citizen and g.privacy_mode == privacy.CONFIDENTIAL:  # evidence in its first form, encrypted (api/privacy.py opens it)
        (settings.upload_dir / f"{pid}.orig").write_bytes(vault.seal_bytes(data if use_location or facts["lat"] is None else _without_gps(data)))
        facts |= {"lat": None, "lng": None}
        original = True
    elif citizen and not use_location:
        facts |= {"lat": None, "lng": None}
    db.add(Photo(id=pid, grievance_id=g.id, user_id=g.user_id if citizen else None, kind=kind, uploaded_by=by, size=size, task_id=task.id if task else None, **facts))
    if task:
        db.add(TaskUpdate(task_id=task.id, grievance_id=g.id, kind="EVIDENCE", note="Photo added", by=by))
    append_audit(db, actor="CITIZEN" if citizen else "HUMAN_OFFICER", agent=None if citizen else by, tool="add_photo", record_id=g.id,
                 trace_id=g.trace_id, summary=f"Photo added ({kind}, {size // 1024} KB, metadata removed{', original kept encrypted' if original else ''}){f' for {task.id}' if task else ''}")
    if citizen and kind == "before" and not privacy.is_protected(g, db.get(Category, g.category_id) if g.category_id else None):
        db.commit()  # the photo is safe whatever happens next
        try:
            scene.describe(db, db.get(Photo, pid), g)
            duplicate.look_again(db, g)
            db.commit()
        except Exception as e:  # grouping is a help for officers; it never breaks an upload
            db.rollback()
            logging.getLogger("pratisaad").warning("Grouping after a photo failed: %s", type(e).__name__)
    result = _check(db, g) if kind == "after" or (g.evidence and kind == "before") else None
    return {"id": pid, "kind": kind, **({"evidence": result} if result and not citizen else {})}


WORDS = {"PLAUSIBLE": "looks plausible", "NEEDS_REVIEW": "suspicious, a person must look", "MORE_EVIDENCE": "more evidence is needed",
         "ACCEPTED": "accepted", "REJECTED": "rejected", "MORE_REQUESTED": "more evidence requested"}


def _record(db: Session, g: Grievance, message: str, data: dict) -> None:
    """The verification history: one row per check and per decision, never changed afterwards. Also shown in the case timeline."""
    policy.add_event(db, g, "EVIDENCE", f"evidence:{g.id}:{secrets.token_hex(6)}", message, data)


def _check(db: Session, g: Grievance) -> dict | None:
    """Compare again after every new photo. A new picture always needs a new decision by a person."""
    result = evidence.check(db, g)
    if result is None:
        return None
    if (g.evidence or {}).get("after"):
        old = {k: v for k, v in g.evidence.items() if k != "previous"}
        result["previous"] = g.evidence.get("previous", []) + [old]
    elif g.evidence:
        result["previous"] = g.evidence.get("previous", [])
    g.evidence = result
    _record(db, g, f"Photo check: {WORDS[result['verdict']]}", {"step": "CHECK", "by": "SYSTEM", **{k: result[k] for k in ("verdict", "matched", "suspicious", "uncertain", "ask_for", "before", "after", "uploaded_by")}})
    if result["verdict"] == "NEEDS_REVIEW":
        g.gate_decision, g.gate_rule = "HUMAN_REVIEW", "R12_EVIDENCE"
        g.gate_reason = "The after photo looks reused or does not match: " + "; ".join(result["suspicious"])
        db.add(Alert(type="EVIDENCE_SUSPICIOUS", grievance_id=g.id, message=f"{g.id}: {'; '.join(result['suspicious'])}. Another officer must check it."))
    elif result["verdict"] == "MORE_EVIDENCE":
        db.add(Alert(type="EVIDENCE_NEEDED", grievance_id=g.id, message=f"{g.id}: please add {'; '.join(result['ask_for'])}."))
    append_audit(db, actor="SYSTEM", agent="EvidenceCheck", tool="compare_photos", record_id=g.id, trace_id=g.trace_id, policy_rule="A person decides on evidence; the check only advises",
                 summary=f"{result['verdict']}. Matched: {len(result['matched'])}; suspicious: {'; '.join(result['suspicious']) or 'none'}; unknown: {len(result['uncertain'])}"[:500])
    return result


class DecisionIn(BaseModel):
    decision: Literal["ACCEPT", "REJECT", "MORE"] | None = None
    accept: bool | None = None  # the older form of the same answer
    note: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def _one(self):
        if self.decision is None:
            if self.accept is None:
                raise ValueError("decision is required: ACCEPT, REJECT or MORE")
            self.decision = "ACCEPT" if self.accept else "REJECT"
        return self


@router.get("/grievances/{gid}/evidence/history")
def evidence_history(gid: str, who: Who = Depends(require_officer), db: Session = Depends(get_db)):
    """Every check and every decision about the photos of this case, oldest first."""
    case_grievance(db, who, gid)
    return [{"at": iso(e.at), "text": e.message, **e.data} for e in
            db.scalars(select(CaseEvent).where(CaseEvent.grievance_id == gid, CaseEvent.kind == "EVIDENCE").order_by(CaseEvent.id))]


@router.get("/grievances/{gid}/evidence")
def read_evidence(gid: str, who: Who = Depends(require_officer), db: Session = Depends(get_db)):
    return case_grievance(db, who, gid).evidence or {}


@router.post("/grievances/{gid}/evidence/decision")
def decide_evidence(gid: str, body: DecisionIn, who: Who = Depends(require_officer), db: Session = Depends(get_db)):
    """An officer accepts the photos, rejects them, or asks for more. Accepting never closes the case; the citizen still confirms."""
    require_scope(not who.service, "A signed-in person must decide about evidence", db=db, who=who, action="decide on evidence")
    g = lead_grievance(db, who, gid)
    require_scope(who.sees_district or who.level in ("SUPERVISOR", "SENIOR"), "A supervisor or senior officer decides about evidence", db=db, who=who, action="decide on evidence", g=g)
    ev, note = g.evidence or {}, mask_pii(body.note.strip())[0]
    if not ev.get("after"):
        raise HTTPException(409, "There is no after photo to decide on")
    accept = body.decision == "ACCEPT"
    if ev.get("decision") and not (ev["decision"] == "MORE_REQUESTED" and body.decision != "MORE"):
        raise HTTPException(409, f"This evidence was already decided ({WORDS[ev['decision']]}). Add a new photo to check again")
    # Two people, always: the automatic check cannot recognise every trick, so nobody accepts a photo they sent themselves
    require_scope(not (accept and ev["uploaded_by"] == who.username), "You uploaded this photo, so another supervisor or senior officer must accept it", db=db, who=who, action="accept own evidence", g=g)
    if (not accept or ev["verdict"] != "PLAUSIBLE") and len(note) < 5:
        raise HTTPException(422, "Say what is still needed" if body.decision == "MORE" else "Give a reason, for example what you saw on site")
    g.evidence = {**ev, "decision": {"ACCEPT": "ACCEPTED", "REJECT": "REJECTED", "MORE": "MORE_REQUESTED"}[body.decision], "decided_by": who.username, "decided_at": iso(utcnow()), "decision_note": note}
    append_audit(db, actor="HUMAN_OFFICER", agent=who.username, tool="decide_evidence", record_id=g.id, trace_id=g.trace_id,
                 summary=f"{g.evidence['decision']} ({ev['verdict']}): {note or '-'}")
    _record(db, g, f"Photos {WORDS[g.evidence['decision']]} by {who.username}" + (f": {note}" if note else ""),
            {"step": "DECISION", "by": who.username, "decision": g.evidence["decision"], "verdict": ev["verdict"], "note": note, "before": ev["before"], "after": ev["after"]})
    if body.decision == "MORE":
        db.add(Alert(type="EVIDENCE_NEEDED", grievance_id=g.id, message=f"{g.id}: {who.username} asks for more evidence: {note}"))
        if g.assigned_dept:
            alert_department(db, g, g.assigned_dept, "EVIDENCE_NEEDED", Actor(actor="HUMAN_OFFICER", agent=who.username, trace_id=g.trace_id, reason="More evidence needed"), f"{g.id}: please add: {note}")
    db.commit()
    return g.evidence


def _list(db: Session, gid: str) -> list[dict]:
    return [{"id": p.id, "kind": p.kind, "at": iso(p.created_at), **({"task_id": p.task_id} if p.task_id else {})} for p in _photos(db, gid)]


def _photos(db: Session, gid: str) -> list[Photo]:
    return list(db.scalars(select(Photo).where(Photo.grievance_id == gid).order_by(Photo.created_at)))


def _visible(db: Session, who: Who, gid: str) -> list[Photo]:
    """The department that leads the case sees every photo. One with only a task sees the photos of its own tasks, and the
    citizen's picture of the place unless the case is protected."""
    g = scoped_grievance(db, who, gid)
    photos = _photos(db, gid)
    if is_lead(db, who, g):
        return photos
    own = set(db.scalars(select(CaseTask.id).where(CaseTask.grievance_id == gid, CaseTask.department_id == who.department_id)))
    open_ = not privacy.is_protected(g, db.get(Category, g.category_id) if g.category_id else None)
    return [p for p in photos if p.task_id in own or (open_ and p.task_id is None and p.kind == "before")]


def _file(db: Session, gid: str, pid: str) -> FileResponse:
    p = db.get(Photo, pid)
    path = settings.upload_dir / f"{pid}.jpg"
    if p is None or p.grievance_id != gid or not path.is_file():
        raise HTTPException(404, "Photo not found")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=600",
                                                                 "X-Content-Type-Options": "nosniff"})


@router.post("/me/complaints/{gid}/photos", status_code=201)
async def citizen_add(gid: str, file: UploadFile = File(...), use_location: bool = Form(False), key: str | None = Form(None, max_length=80), user: Filer = Depends(require_filer), db: Session = Depends(get_db)):
    limit(f"photo:{user.id}", 20, 3600)
    g = owned_grievance(db, user, gid)
    if g.status == "CLOSED":
        raise HTTPException(409, "This complaint is closed")
    return _add(db, g, await file.read(MAX_BYTES + 1), kind="before", by="citizen", citizen=True, use_location=use_location, key=key)


@router.get("/me/complaints/{gid}/location")
def my_location(gid: str, user: Filer = Depends(require_filer), db: Session = Depends(get_db)):
    """Is a position kept for this complaint? The citizen may take it back at any time."""
    g = owned_grievance(db, user, gid)
    shared = db.scalar(select(CaseLocation.id).where(CaseLocation.grievance_id == g.id, CaseLocation.source != "OFFICER").limit(1)) \
        or db.scalar(select(Photo.id).where(Photo.grievance_id == g.id, Photo.uploaded_by == "citizen", Photo.lat.is_not(None)).limit(1))
    return {"shared": shared is not None}


@router.delete("/me/complaints/{gid}/location", status_code=204)
def remove_my_location(gid: str, user: Filer = Depends(require_filer), db: Session = Depends(get_db)):
    g = owned_grievance(db, user, gid)
    place.forget(db, g.id)
    g.place_source = "MANUAL" if g.taluka or g.locality else None
    append_audit(db, actor="CITIZEN", tool="remove_location", record_id=g.id, trace_id=g.trace_id, summary="The citizen removed the shared position; the written place stays")


class FieldPointIn(BaseModel):
    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    lng: float = Field(ge=-180, le=180, allow_inf_nan=False)
    accuracy: float | None = Field(default=None, ge=0, le=1_000_000, allow_inf_nan=False)


@router.get("/grievances/{gid}/location")
def read_location(gid: str, who: Who = Depends(require_officer), db: Session = Depends(get_db)):
    """Where the problem is, where the photo was taken and where an officer checked it. Only for the department that leads the case."""
    return place.view(db, case_grievance(db, who, gid, "read the location"))


@router.post("/grievances/{gid}/location", status_code=201)
def field_location(gid: str, body: FieldPointIn, who: Who = Depends(require_officer), db: Session = Depends(get_db)):
    """One measurement at the site, started by the officer. Officers are not followed."""
    require_scope(not who.service, "A signed-in person must record a site visit", db=db, who=who, action="record a site visit")
    g = lead_grievance(db, who, gid, "record a site visit")
    if g.status == "CLOSED":
        raise HTTPException(409, "This complaint is closed")
    db.add(CaseLocation(grievance_id=g.id, source="OFFICER", lat=round(body.lat, 6), lng=round(body.lng, 6), accuracy_m=body.accuracy, at=utcnow(), by=who.username, differs=False))
    append_audit(db, actor="HUMAN_OFFICER", agent=who.username, tool="field_location", record_id=g.id, trace_id=g.trace_id, summary="Position recorded at the site (the position itself is not in this log)")
    return place.view(db, g)


@router.get("/me/complaints/{gid}/photos")
def citizen_list(gid: str, user: Filer = Depends(require_filer), db: Session = Depends(get_db)):
    return [p for p in _list(db, owned_grievance(db, user, gid).id) if "task_id" not in p]


@router.get("/me/complaints/{gid}/photos/{pid}")
def citizen_view(gid: str, pid: str, user: Filer = Depends(require_filer), db: Session = Depends(get_db)):
    return _file(db, owned_grievance(db, user, gid).id, pid)


@router.post("/grievances/{gid}/photos", status_code=201)
async def officer_add(gid: str, file: UploadFile = File(...), kind: Literal["before", "after"] = Form("after"), who: Who = Depends(require_officer), db: Session = Depends(get_db)):
    """Proof of the finished work ("after"), or the place before the work when the citizen sent no photo ("before")."""
    g = scoped_grievance(db, who, gid)
    require_scope(is_lead(db, who, g), "Your department only has a task in this case: add the photo to the task", db=db, who=who, action="add a photo to the case", g=g)
    return _add(db, g, await file.read(MAX_BYTES + 1), kind=kind, by=who.username)


@router.get("/grievances/{gid}/photos")
def officer_list(gid: str, who: Who = Depends(require_officer), db: Session = Depends(get_db)):
    return [{"id": p.id, "kind": p.kind, "at": iso(p.created_at), **({"task_id": p.task_id} if p.task_id else {})} for p in _visible(db, who, gid)]


@router.get("/grievances/{gid}/photos/{pid}")
def officer_view(gid: str, pid: str, who: Who = Depends(require_officer), db: Session = Depends(get_db)):
    if pid not in {p.id for p in _visible(db, who, gid)}:
        raise HTTPException(404, "Photo not found")
    return _file(db, gid, pid)


def add_for_task(db: Session, t: CaseTask, data: bytes, by: str) -> dict:
    g = db.get(Grievance, t.grievance_id)
    out = _add(db, g, data, kind="task", by=by, task=t)
    p = db.get(Photo, out["id"])
    if problem := evidence.reused(db, p):
        db.add(TaskUpdate(task_id=t.id, grievance_id=g.id, kind="EVIDENCE", note=f"{problem}. A supervisor must look at it.", by="SYSTEM"))
        db.add(Alert(type="TASK_EVIDENCE", grievance_id=g.id, message=f"{t.id} ({t.department_id}): {problem[0].lower()}{problem[1:]}. A supervisor must check it."))
        db.commit()
    return {**out, "problem": problem}
