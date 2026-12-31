"""Start a complaint with photos only, and the officer's view of what the image model said.

    POST /api/intake/photo                    photos + consent -> what is visible, and the question for the citizen. No photo is stored.
    POST /api/intake/draft  {photo, answer}   the citizen's answer -> the ordinary conversation starts (api/intake.py)
    GET  /api/grievances/{id}/visual          officers: photo, suggestion, the citizen's confirmation, related incidents
    POST /api/grievances/{id}/visual/correct  the leading department corrects a wrong reading; every correction is kept"""
import logging
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.agents import duplicate
from app.api.auth import AnonFiler, Filer, note_claims, require_filer, require_officer
from app.api.grievances import _run
from app.db.models import CaseEvent, Category, Grievance, Incident, Photo, PhotoReading
from app.db.session import get_db
from app.services import policy, privacy, visual_intake as visual
from app.services.access import Who, lead_grievance
from app.services.actions import change_category
from app.services.audit_chain import append_audit
from app.services.authorize import officer_may
from app.services.clean_json import CleanJSON
from app.services.llm import LLMError
from app.services.pii import mask_pii
from app.services.ratelimit import limit
from app.services.tracing import hide_text
from app.utils import iso, utcnow

log = logging.getLogger("pratisaad.photo")
router = APIRouter(prefix="/api", tags=["photo intake"], default_response_class=CleanJSON)
KEEP = timedelta(hours=24)


def forget_old(db: Session) -> int:
    """Readings that never became a complaint."""
    n = db.execute(delete(PhotoReading).where(PhotoReading.created_at < utcnow() - KEEP)).rowcount
    db.commit()
    return n


def own_reading(db: Session, rid: str, user: Filer) -> PhotoReading | None:
    row = None if isinstance(user, AnonFiler) else db.get(PhotoReading, rid)
    return row if row and row.owner == user.id and row.created_at >= utcnow() - KEEP else None


@router.post("/intake/photo", dependencies=[Depends(note_claims)])
async def read_photos(files: list[UploadFile] = File(...), consent: bool = Form(False), private: bool = Form(False), language: str = Form("en", pattern="^(mr|hi|en)$"),
                      user: Filer = Depends(require_filer), db: Session = Depends(get_db)):
    """What do these photos show? Only a suggestion: nothing is registered, and the citizen answers first."""
    if private or isinstance(user, AnonFiler):  # decided before the picture is even read
        raise HTTPException(409, {"code": "private_photo", "message": "Photos of a confidential or anonymous report are never sent to an outside AI service. Please describe the problem; the photo can be added."})
    if not consent:
        raise HTTPException(422, {"code": "consent_needed", "message": "Please agree first that the photo may be analysed by an outside AI service"})
    if not 1 <= len(files) <= visual.MAX_PHOTOS:
        raise HTTPException(422, f"Send 1 to {visual.MAX_PHOTOS} photos")
    limit(f"photo:{user.id}", 20, 3600)
    raw = [await f.read(visual.MAX_BYTES + 1) for f in files]
    return await run_in_threadpool(_read, db, user, raw, language)


def _read(db: Session, user: Filer, raw: list[bytes], lang: str) -> dict:
    try:
        copies = [visual.small_copy(x) for x in raw]
    except visual.NotAPhoto as e:
        raise HTTPException(e.status, str(e))
    usable = [i for i, (_, m) in enumerate(copies) if not visual.nothing_on_it(m)]
    empty = {"image_quality": "unusable", "objects": [], "problems": [], "not_visible": [], "instructions": False}
    if not usable:
        r = {"status": "bad", **empty}
    elif not visual.available():
        r = {"status": "unavailable", **empty, "image_quality": "clear"}
    else:
        try:
            with hide_text(True):  # traces can be public: no words about a private photo in them
                r = visual.understand(db, [copies[i][0] for i in usable], lang)
            for p in r["problems"]:  # numbers of the photos as the citizen sent them
                p["photos"] = [usable[i - 1] + 1 for i in p["photos"]]
        except LLMError as e:
            log.warning("photo not understood: %s", str(e)[:200])
            r = {"status": "unavailable", **empty, "image_quality": "clear"}
    r["phash"] = [m["phash"] for _, m in copies]
    forget_old(db)
    rid = None
    if r["status"] in ("problem", "none"):
        rid = uuid.uuid4().hex
        db.add(PhotoReading(id=rid, owner=user.id, data=r))
        append_audit(db, actor="AI_SYSTEM", agent="VisualIntake", model=r.get("model") or "local-check", confidence=0.0, tool="read_photo", record_id=f"PHOTO-{rid[:10]}",
                     policy_rule="A photo is only a suggestion; the citizen confirms",
                     summary=f"{r['status']}: {', '.join(p['code'] for p in r['problems']) or 'no problem recognised'}; {len(raw)} photo(s), consent given, no photo stored"
                             + ("; writing in the picture that asked for something was ignored" if r["instructions"] else ""))
        db.commit()
    main = r["problems"][0] if r["problems"] else None
    talk = visual.question(r, lang)
    return {"reading_id": rid, "status": r["status"], "image_quality": r["image_quality"], "civic_problem_visible": bool(main), "detected_objects": r["objects"],
            "observed_problem": visual.label(main, lang) if main else None, "additional_observations": [x for p in r["problems"] for x in p["visible"]],
            "suggested_category": main and main["category"], "suggested_category_id": main and main["category_id"], "suggested_department": main and main["department_id"],
            "suggested_description": main and (main["description_local"] or main["description_en"]), "possible_safety_concern": visual.is_dangerous(r), "emergency": visual.is_emergency(r),
            "requires_clarification": True, "next_question": talk["question"], "notes": talk["notes"], "choices": talk["choices"],
            "evidence": {"visible": [x for p in r["problems"] for x in p["visible"]], "inferred": [x for p in r["problems"] for x in p["inferred"]],
                         "to_confirm": [visual.label(p, lang) for p in r["problems"]], "cannot_be_seen": r["not_visible"]},
            "problems": [{k: p[k] for k in ("code", "category_id", "category", "department_id", "photos")} | {"name": visual.label(p, lang)} for p in r["problems"]],
            "private_tank": visual.private_tank(lang) if main and any(p["code"] == "overflowing_water_tank" for p in r["problems"]) else None, "model": r.get("model"), "ms": r.get("ms")}


def start(db: Session, user: Filer, rid: str, answer: str | None, lang: str) -> tuple[str | None, dict | None]:
    """(first message of the conversation, the record kept with the draft) for the citizen's answer. answer=None: they describe it themselves."""
    row = own_reading(db, rid, user)
    if row is None:
        raise HTTPException(404, {"code": "photo_expired", "message": "The photo analysis has expired; please describe the problem"})
    r, picked = row.data, []
    if answer and answer != "no":
        picked = visual.chosen(r, answer)
        if not picked:
            raise HTTPException(422, "This answer does not fit the photo")
    said = "CONFIRMED" if picked and len(picked) == len(r["problems"]) else "PARTLY_CONFIRMED" if picked else "DESCRIBED_BY_CITIZEN"
    record = {"citizen": said, "answer": answer or "no", "problems": r["problems"], "chosen": [p["code"] for p in picked], "objects": r["objects"], "not_visible": r["not_visible"],
              "image_quality": r["image_quality"], "model": r.get("model"), "phash": r["phash"], "at": iso(row.created_at), "instructions": r["instructions"]}
    return (visual.first_message(picked, answer or "", lang) if picked else None), record


# ---------------------------------------------------------------- officers
def _view(db: Session, g: Grievance) -> dict:
    v = g.visual
    cat = db.get(Category, g.category_id) if g.category_id else None
    if privacy.is_protected(g, cat):
        return {"available": False, "reason": "Photos of a protected case are never analysed by an outside AI service."}
    photos = list(db.scalars(select(Photo).where(Photo.grievance_id == g.id, Photo.kind == "before").order_by(Photo.created_at)))
    seen = [{"id": p.id, "observations": (p.scene or {}).get("observations")} for p in photos]
    if not v and not any(p["observations"] for p in seen):
        return {"available": False, "reason": "This complaint was not started with a photo." if visual.available() else "No image model is set up, so photos are not analysed."}
    d = (g.ai_details or {}).get("duplicate") or {}
    inc = db.get(Incident, g.incident_id) if g.incident_id else None
    cats = {c.category_id: f"{c.category} / {c.subcategory}" for c in db.scalars(select(Category))}
    chosen = [p for p in (v or {}).get("problems", []) if not v["chosen"] or p["code"] in v["chosen"]]
    events = db.scalars(select(CaseEvent).where(CaseEvent.grievance_id == g.id, CaseEvent.kind == "VISUAL").order_by(CaseEvent.id))
    return {"available": True, "photos": seen, "started_with_photo": bool(v), "model": (v or {}).get("model"), "citizen": (v or {}).get("citizen"), "image_quality": (v or {}).get("image_quality"),
            "problems": [{"code": p["code"], "name": visual.label(p, "en"), "description": p["description_en"], "visible": p["visible"], "inferred": p["inferred"],
                          "category": p["category"], "category_id": p["category_id"], "department_id": p["department_id"]} for p in chosen],
            "objects": (v or {}).get("objects", []), "cannot_be_seen": (v or {}).get("not_visible", []), "category_now": cats.get(g.category_id or ""), "category_id_now": g.category_id,
            "related": [{"grievance_id": s["grievance_id"], "level": s.get("level"), "explanation": s.get("explanation")} for s in (g.duplicate_suggestions or [])],
            "incident": {"id": inc.id, "members": inc.member_count, "explanation": inc.explanation or (d.get("best") or {}).get("explanation")} if inc else None,
            "correction": (v or {}).get("correction"), "history": [{"at": iso(e.at), "text": e.message, **e.data} for e in events],
            "choices": [{"code": s.code, "name": s.name[0]} for s in visual.CATALOGUE.values()],
            "note": "A reading of the photo by an AI model, confirmed or changed by the citizen. It is no proof, and it decided nothing alone."}


@router.get("/grievances/{gid}/visual")
def read_visual(gid: str, who: Who = Depends(require_officer), db: Session = Depends(get_db)):
    return _view(db, lead_grievance(db, who, gid))


class CorrectionIn(BaseModel):
    code: str = Field(max_length=40)  # one of the catalogue, or "none": no civic problem in the photo
    category_id: str | None = Field(default=None, pattern=r"^C\d{3}$")
    note: str = Field(min_length=5, max_length=500)

    @field_validator("code")
    @classmethod
    def _known(cls, v: str) -> str:
        if v != "none" and v not in visual.CATALOGUE:
            raise ValueError("unknown problem")
        return v


@router.post("/grievances/{gid}/visual/correct")
def correct_visual(gid: str, body: CorrectionIn, who: Who = Depends(require_officer), db: Session = Depends(get_db)):
    """The original reading stays; the correction counts from now on, for the officer's view and for grouping."""
    g = officer_may(db, who, "change_category", gid)
    if who.service:
        raise HTTPException(403, "A signed-in person must correct the reading")
    if not _view(db, g)["available"]:
        raise HTTPException(409, "There is no photo analysis to correct")
    v, note = g.visual or {"citizen": None, "problems": [], "chosen": [], "objects": [], "not_visible": [], "phash": [], "model": None}, mask_pii(body.note.strip())[0]
    before = (v.get("correction") or {}).get("code") or ", ".join(v["chosen"] or [p["code"] for p in v["problems"]]) or "nothing"
    if body.category_id and body.category_id != g.category_id:
        if body.category_id not in policy.active(db).categories:
            raise HTTPException(422, f"{body.category_id} is not in the active policy")
        _run(db, change_category, db, g, body.category_id, who.username, note)
    g.visual = {**v, "correction": {"code": body.code, "by": who.username, "at": iso(utcnow()), "note": note}}
    policy.add_event(db, g, "VISUAL", f"visual:{g.id}:{uuid.uuid4().hex[:12]}", f"Photo analysis corrected by {who.username}: {before} -> {body.code}", {"by": who.username, "from": before, "to": body.code, "note": note, "category_id": body.category_id})
    append_audit(db, actor="HUMAN_OFFICER", agent=who.username, tool="correct_visual", record_id=g.id, trace_id=g.trace_id, summary=f"Photo analysis {before} -> {body.code}: {note}"[:500])
    db.commit()
    duplicate.look_again(db, g)
    db.commit()
    return _view(db, g)
