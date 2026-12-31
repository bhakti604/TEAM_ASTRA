"""Citizen intake flow.

1. POST /api/intake/draft   text -> what was understood, plus the next question if something is still missing
2. POST /api/intake/draft   with draft_id + answer -> repeat until ready_to_submit (greetings, corrections, "cancel" work too)
3. POST /api/intake/submit  citizen confirms (may edit fields) -> checked again -> grievance created -> agent pipeline runs

The conversation itself is app/agents/dialogue.py. ready_to_submit is decided by code, and /submit repeats that check on the
version the citizen confirmed, so an edited, old, offline or hand-made request cannot register an incomplete complaint.

Poor connection: every step can be repeated safely. An unfinished draft is kept in the database for 30 days, a draft
request with the same client_id returns the same draft, and submitting the same draft twice (also at the same moment,
or after a crash) returns the same grievance and reference number.

Nothing is created before step 3. Safety findings from step 1 are kept server-side, so a
client cannot erase a sensitive or injection flag by editing the draft it sends back.

Privacy: with a private code (X-Private-Code) the draft belongs to the code and to nobody's account. In an account, a
draft about harassment, violence, children, corruption ... becomes CONFIDENTIAL the moment that is noticed: the row no
longer names the account, its content is encrypted, and Gemini is not used. The citizen may also move it to anonymous.
"""
import hashlib
import threading
import uuid
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents.action import issue_held
from app.agents.graph import run_pipeline
from app.agents import dialogue, duplicate
from app.agents.dialogue import Out, Talk
from app.agents.intake import IntakeDraft, confirmation_card, helpline_message
from app.api import photo_intake
from app.api.auth import AnonFiler, Filer, note_claims, require_filer
from app.api.grievances import grievance_view, why_card
from app.api.schemas import GrievanceCreate
from app.db.models import AnonymousAccess, Category, DraftEvent, Grievance, HistoryCase, Incident, SavedDraft, Support
from app.db.session import get_db
from app.services import area, draft_log, issue_decomposition, place, policy, privacy, questions, vault
from app.services.audit_chain import append_audit
from app.services.grievance_service import Private, create_grievance_record
from app.services.geo import TALUKA_COORDS
from app.services.known_issue import find_known_issue, find_match, view
from app.services.lifecycle import change_status
from app.services.llm import get_llm
from app.services.offline_ai import detect_language, english_keywords
from app.config import settings
from app.services.pii import citizen_ref, mask_buildings, mask_pii
from app.services.security import log_refused
from app.services.ratelimit import limit
from app.services.safety_terms import injection_matches, sensitive_matches
from app.services.events import emit
from app.services.talk_text import say
from app.services.untrusted import genuine_part
from app.services.tracing import hide_text, trace_root
from app.utils import iso, utcnow

router = APIRouter(prefix="/api/intake", tags=["intake"], dependencies=[Depends(note_claims)])

MAX_DRAFTS = 20  # unfinished drafts kept per citizen
_locks = [threading.Lock() for _ in range(64)]  # one submission of a draft at a time (the database key covers other processes)
_places: tuple[list[str], dict[str, str]] | None = None

REGISTERED = {
    "en": "Your complaint {id} is registered. You will get updates here.",
    "hi": "आपकी शिकायत {id} दर्ज हो गई है। आपको यहीं अपडेट मिलेंगे।",
    "mr": "तुमची तक्रार {id} नोंदवली आहे. तुम्हाला इथेच अपडेट मिळतील.",
}


class DraftIn(BaseModel):
    text: str | None = Field(default=None, min_length=1, max_length=5000)
    language_hint: Literal["mr", "hi", "en"] | None = None
    draft_id: str | None = None
    answer: str | None = Field(default=None, max_length=1000)
    misses: int = Field(default=0, ge=0, le=20)  # unclear messages so far, before there is a draft (only changes the wording)
    # Made by the app before sending: a repeated request returns the same draft (or the same reply to an answer).
    client_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9-]{8,64}$")
    # From /api/stt, so a voice complaint stays one Langfuse trace from recording to routing.
    trace_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    # The complaint starts with a photo (api/photo_intake.py). photo_answer: which suggestion is right; without it the citizen describes the problem in `text`.
    photo: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    photo_answer: str | None = Field(default=None, pattern=r"^(yes|all|public|private_yes|unsure|only:[1-4])$")
    privacy: Literal["NORMAL", "CONFIDENTIAL"] | None = None  # ANONYMOUS needs a private code instead of an account


class SubmitIn(BaseModel):
    draft_id: str
    draft: IntakeDraft
    contact: str | None = Field(default=None, max_length=120)
    channel: Literal["web", "voice", "whatsapp", "ivr", "simulator"] = "web"
    audio_url: str | None = None
    image_before: str | None = None
    different: bool = False  # the citizen saw the notice "already reported" and said that this is another problem
    spot: place.Spot | None = None  # optional: the position the citizen confirmed as the place of the problem
    attempts: int = Field(default=1, ge=1, le=10_000)  # how often the device tried before this one arrived


def _known_places(db: Session) -> tuple[list[str], dict[str, str]]:
    """(all known localities, locality -> its taluka where that is unambiguous), from the district's own case history."""
    global _places
    if _places is None:
        homes: dict[str, set[str]] = {}
        for loc, tal in db.execute(select(HistoryCase.locality, HistoryCase.taluka).distinct()):
            homes.setdefault(loc, set()).add(tal)
        _places = sorted(homes), {k: next(iter(v)) for k, v in homes.items() if len(v) == 1}
    return _places


def _context(db: Session) -> dict:
    localities, homes = _known_places(db)
    active = {c for c in policy.active(db).categories}
    names = tuple(c.subcategory for c in db.scalars(select(Category)) if c.category_id in active)
    return {"localities": localities, "homes": homes, "names": names}


def _lock_for(draft_id: str) -> threading.Lock:
    return _locks[int(hashlib.sha1(draft_id.encode()).hexdigest(), 16) % len(_locks)]


def _own(db: Session, draft_id: str, user: Filer) -> SavedDraft | None:
    row = db.get(SavedDraft, draft_id, populate_existing=True)
    return row if row and (row.user_id == user.id if row.owner_key is None else row.owner_key == _owner(user)) else None


def _owner(user: Filer) -> str:
    return user.verifier if isinstance(user, AnonFiler) else vault.owner_key(user.id)


def _drafts_of(user: Filer):
    own = SavedDraft.owner_key == _owner(user)
    return own if isinstance(user, AnonFiler) else own | (SavedDraft.owner_key.is_(None) & (SavedDraft.user_id == user.id))


def _data(row: SavedDraft) -> dict:
    return vault.unseal(row.data["sealed"]) if "sealed" in row.data else row.data


def _put(row: SavedDraft, data: dict) -> None:
    row.data = {"sealed": vault.seal(data)} if row.owner_key else data


START = {"mode": privacy.NORMAL, "auto": False, "topics": [], "words": []}


def _is_private(entry: dict) -> bool:
    return entry["privacy"]["mode"] != privacy.NORMAL


def _load(db: Session, row: SavedDraft) -> dict:
    data = _data(row)
    entry = {"privacy": START, **data, "draft": IntakeDraft(**data["draft"])}
    if data.get("talk"):
        return {**entry, "talk": Talk(**data["talk"])}
    # Saved before conversations had a memory: read its messages again under today's rules.
    out = dialogue.rebuild(get_llm(), entry["text"].split("\n"), **_context(db))
    if out is None or not out.talk.started:
        return {**entry, "talk": Talk(expected="problem", lang=entry["draft"].language if entry["draft"].language in ("mr", "hi") else "en")}
    out.draft.sensitive_hint = out.draft.sensitive_hint or entry["draft"].sensitive_hint
    return {**entry, "draft": out.draft, "talk": out.talk}


def _save(db: Session, draft_id: str, user: Filer, entry: dict, log: str | None = "DRAFT_SAVED") -> SavedDraft:
    d: IntakeDraft = entry["draft"]
    row = db.get(SavedDraft, draft_id)
    if row is None:
        old = db.scalars(select(SavedDraft).where(_drafts_of(user), SavedDraft.grievance_id.is_(None))
                         .order_by(SavedDraft.updated_at.desc()).offset(MAX_DRAFTS - 1)).all()
        for o in old:
            db.delete(o)
        row = SavedDraft(id=draft_id, user_id=0)
        db.add(row)
    # a private draft does not name the account, and its words are encrypted
    row.owner_key, row.user_id = (_owner(user), 0) if _is_private(entry) else (None, user.id)
    _put(row, {"text": entry["text"], "draft": d.model_dump(), "signals": entry["signals"], "trace_id": entry["trace_id"], "degraded": entry["degraded"],
               "talk": entry["talk"].model_dump(), "privacy": entry["privacy"], "photo": None if _is_private(entry) else entry.get("photo")})
    row.urgent = bool(d.sensitive_hint or d.urgency == "high")
    row.updated_at, row.reminded_at = utcnow(), None
    if log:
        draft_log.log(db, draft_id, log)
    db.commit()
    return row


def _draft_response(db: Session, draft_id: str, entry: dict, out: Out | None = None) -> dict:
    d, t = entry["draft"], entry["talk"]
    if out:
        notes, question, choices = out.notes, out.question, out.choices
    else:
        notes, question, choices = dialogue.ask_again(t)
    ready = t.expected is None and bool(t.problem)
    # Repeat-complaint notice (never for sensitive drafts, never revealing another citizen's details)
    known = find_known_issue(db, description_en=d.description_en, taluka=d.taluka, locality=d.locality, text=d.description_original, landmark=d.landmark, lang=d.language) if ready and not d.sensitive_hint and not _is_private(entry) else None
    return {
        "draft_id": draft_id,
        "draft": d.model_dump(),
        "safe_mode": t.private,
        "emergency": t.emergency,
        "helpline_message": helpline_message(t.lang) if t.private else None,
        "notes": notes,
        "follow_up_question": None if ready else question,
        "asking": t.expected,
        "choices": choices,
        "action": out.action if out else None,
        "resend": out.resend if out else None,
        "missing": {"required": t.missing(), "optional": t.optional_missing()},
        "issues": issue_decomposition.as_result(db, issue_decomposition.Analysis("unclear" if t.expected == "related" else "mixed" if any(i["sensitive"] for i in t.issues) else "independent",
                                                                                 [issue_decomposition.Issue(**{k: v for k, v in i.items() if k != "earlier"}) for i in t.issues])) if t.issues else None,
        "relationship": t.relation,
        "outside": outside_view(t, bool(out and out.services)) if t.outside else None,
        "hint": say("hint_area", t.lang) if ready and t.taluka and not (t.locality or t.landmark or t.private) else None,
        "ready_to_submit": ready,
        "confirmation_card": confirmation_card(d) if ready else None,
        "degraded": entry["degraded"],
        "engine": out.engine if out else None,
        "lang": t.lang,
        "trace_id": entry["trace_id"],
        "known_issue": known,
        "privacy": {k: entry["privacy"][k] for k in ("mode", "auto", "topics")},
    }


def outside_view(t: Talk, services: bool = False) -> dict:
    """The structured answer for a place in another district."""
    return {**area.OutsideArea(t.outside or "").detail, "message": say("outside" if t.outside != "-" else "outside_unnamed", t.lang, place=t.outside or ""),
            "services": area.services_for(t.outside) if services else []}


def _reply_only(out: Out, trace_id: str) -> dict:
    """A greeting, a question, meaningless text ...: answered, but nothing is saved, because there is no complaint."""
    return {"draft_id": None, "draft": None, "safe_mode": False, "emergency": False, "helpline_message": None, "notes": out.notes, "follow_up_question": out.question,
            "asking": None, "choices": out.choices if out.question or out.kind in ("greeting", "offtopic", "question") else [], "action": out.action, "resend": None,
            "missing": {"required": ["problem_details", "location"], "optional": []}, "hint": None, "ready_to_submit": False, "confirmation_card": None, "degraded": bool(out.failure),
            "engine": out.engine, "lang": out.talk.lang, "trace_id": trace_id, "known_issue": None}


class PointIn(BaseModel):
    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    lng: float = Field(ge=-180, le=180, allow_inf_nan=False)
    accuracy: float | None = Field(default=None, ge=0, le=1_000_000, allow_inf_nan=False)


@router.post("/locate")
def locate(body: PointIn, user: Filer = Depends(require_filer)):
    """Which taluka is this? Asked only after the citizen pressed the button. The position is not stored or logged, and is in the body
    because addresses end up in server logs."""
    limit(f"locate:{user.id}", 60, 3600)
    return place.locate(body.lat, body.lng, body.accuracy)


@router.get("/places")
def places(db: Session = Depends(get_db), user: Filer = Depends(require_filer)):
    """Known place names, offered while the citizen types a location. Any other name can be typed too."""
    localities, homes = _known_places(db)
    return {"talukas": list(TALUKA_COORDS), "localities": [{"name": x, "taluka": homes.get(x)} for x in localities]}


@router.post("/draft")
def make_draft(body: DraftIn, db: Session = Depends(get_db), user: Filer = Depends(require_filer)):
    if isinstance(user, AnonFiler) and (gid := privacy.anonymous_case(db, user.verifier)):
        raise HTTPException(409, {"code": "already_filed", "id": gid, "message": f"This private code belongs to {gid}. A new complaint needs a new code."})
    if not body.draft_id:
        limit(f"draft:{user.id}", 30, 600)
        return _turn(body, db, user, None)
    limit(f"answer:{user.id}", 120, 600)
    with _lock_for(body.draft_id):  # two answers to one draft are handled one after the other
        row = _own(db, body.draft_id, user)
        if row is None or row.grievance_id:
            raise HTTPException(404, "Draft expired or unknown; please start again")
        if not body.answer:
            raise HTTPException(422, "answer is required when continuing a draft")
        return _turn(body, db, user, _load(db, row))


def _turn(body: DraftIn, db: Session, user: Filer, prev: dict | None) -> dict:
    message, seen = body.answer if prev else body.text, None
    if body.photo and not prev and not isinstance(user, AnonFiler) and body.privacy != privacy.CONFIDENTIAL:
        sentence, seen = photo_intake.start(db, user, body.photo, body.photo_answer, body.language_hint or "en")
        message = sentence or message
    if not (message or "").strip():
        raise HTTPException(422, "text is required")
    draft_id = body.draft_id or f"DRAFT-{uuid.uuid4().hex[:10]}"
    if prev:
        t = prev["talk"]
        same_text = t.last_text == hashlib.sha1(mask_pii(message)[0].encode()).hexdigest()
        if (body.client_id and t.last_id == body.client_id) or (not body.client_id and same_text and t.expected is None):
            return _draft_response(db, draft_id, prev)  # the same answer sent again after a lost reply
    elif body.client_id:
        draft_id = f"DRAFT-{hashlib.sha1(f'{user.id}:{body.client_id}'.encode()).hexdigest()[:16]}"
        if row := _own(db, draft_id, user):  # the first request did arrive; only its reply was lost
            if row.grievance_id:
                raise HTTPException(409, {"code": "already_filed", "id": row.grievance_id, "message": f"Already registered as {row.grievance_id}"})
            return _draft_response(db, draft_id, _load(db, row))
    # One Langfuse trace per grievance: it starts here and the submit step reuses it.
    trace_id = prev["trace_id"] if prev else (body.trace_id or uuid.uuid4().hex)
    emit("agent_start", agent="Intake", draft_id=draft_id, trace_id=trace_id)
    masked, hid = mask_pii(message)
    pv = {**(prev["privacy"] if prev else START)}
    if isinstance(user, AnonFiler):
        pv["mode"] = privacy.ANONYMOUS
    elif body.privacy == privacy.CONFIDENTIAL:
        pv["mode"] = privacy.CONFIDENTIAL
    topics = privacy.personal(sensitive_matches(masked))
    inside = pv["mode"] != privacy.NORMAL or bool(topics)  # decided before any model sees the message
    # A public trace must not carry the words of a sensitive complaint, and that is only known after the draft is made.
    hidden = settings.langfuse_public_traces or inside or bool(sensitive_matches(masked)) or bool(prev and prev["draft"].sensitive_hint)
    with privacy.inside(inside), hide_text(hidden), trace_root("IntakeAgent follow-up" if prev else "IntakeAgent", trace_id=trace_id, session_id=draft_id, as_type="agent", tags=["intake"],
                                       input={"message": masked, "asked": prev["talk"].expected if prev else None}) as obs:
        out = dialogue.take_turn(get_llm(), prev["talk"] if prev else None, message, lang=body.language_hint, signals=prev["signals"] if prev else None,
                                 misses=0 if prev else body.misses, **_context(db))
        d, t = out.draft, out.talk
        obs.reveal(not (d.sensitive_hint or inside))
        info = dialogue.log_turn(out, draft_id if t.started else None)
        obs.update(output={"draft": d.model_dump(), "decision": info, "signals": out.signals, "degraded": bool(out.failure)})
    if not prev and not (t.started or t.held):
        emit("agent_end", agent="Intake", draft_id=draft_id, trace_id=trace_id, output={"message": out.kind})
        log_refused(db, None, out.signals.get("refused") or [], "message", actor_ref=citizen_ref(user.phone), trace_id=trace_id)  # no complaint exists that could carry it
        return _reply_only(out, trace_id)

    if prev:  # safety flags can only be added, never removed
        d.sensitive_hint = d.sensitive_hint or prev["draft"].sensitive_hint
        d.asks_to_bypass_rules = d.asks_to_bypass_rules or prev["draft"].asks_to_bypass_rules
    t.last_id, t.last_text = body.client_id, hashlib.sha1(masked.encode()).hexdigest()
    entry = {"text": "\n".join(t.raw), "draft": d, "signals": out.signals, "trace_id": trace_id, "degraded": bool(out.failure), "talk": t, "privacy": pv, "photo": seen or (prev or {}).get("photo")}
    pv["topics"] = sorted(set(pv["topics"]) | set(topics))
    if pv["mode"] == privacy.NORMAL and (t.private or topics):  # protected at once; the citizen can still choose anonymous
        pv["mode"], pv["auto"] = privacy.CONFIDENTIAL, True
    if _is_private(entry) and hid:  # what masking hid (the name of the person complained about ...) stays readable for the authorised
        pv["words"] = [*pv["words"], message.strip()][-20:]
    if out.action == "discard":
        db.delete(_own(db, draft_id, user))
        draft_log.log(db, draft_id, "DISCARDED")
        append_audit(db, actor="CITIZEN", tool="discard_draft", record_id=draft_id, trace_id=trace_id, summary="The citizen discarded an unfinished complaint")
        db.commit()
        return _draft_response(db, draft_id, entry, out)
    if out.parts:
        return _separate(db, user, draft_id, entry, out, prev, body.client_id)
    try:
        _save(db, draft_id, user, entry)
    except IntegrityError:  # the same request arrived twice at the same moment; the other one saved it
        db.rollback()
        return _draft_response(db, draft_id, _load(db, _own(db, draft_id, user)))
    emit("agent_end", agent="Intake", draft_id=draft_id, trace_id=trace_id,
         output={"language": d.language, "taluka": d.taluka, "sensitive": d.sensitive_hint,
                 "bypass_attempt": d.asks_to_bypass_rules, "follow_up": bool(d.follow_up_question)})

    append_audit(db, actor="AI_SYSTEM", agent="IntakeAgent", model=out.model, confidence=d.extraction_confidence,
                 tool="intake_draft", record_id=draft_id, outcome="ERROR" if out.failure else "OK", trace_id=trace_id,
                 summary=(f"engine={out.engine}{f' (Gemini failed: {out.failure})' if out.failure else ''}, message={out.kind}, next={info['next']}, lang={d.language}, taluka={d.taluka}, "
                          f"missing={d.missing_fields}, sensitive={d.sensitive_hint}, bypass_attempt={d.asks_to_bypass_rules}, {out.ms} ms, "
                          f"pii_masked={out.signals.get('pii_masked') or 'none'}"))
    return _draft_response(db, draft_id, entry, out)


def _separate(db: Session, user: Filer, draft_id: str, entry: dict, out: Out, prev: dict | None, client_id: str | None) -> dict:
    """The citizen chose to go on with separate complaints: one draft for each, made only from the words of that issue. Only the reply to
    this request says that they came together; nothing that is stored does, neither for officers nor in the logs."""
    chosen, talk = out.parts, entry["talk"]
    mixed = any(i["sensitive"] for i in talk.issues)
    mode = entry["privacy"]["mode"] if not entry["privacy"]["auto"] else privacy.NORMAL  # what the citizen chose themselves holds for every part
    ctx, made = _context(db), []
    for n, part in enumerate(chosen):
        filer, code = user, None
        if isinstance(user, AnonFiler) and n:  # one private code opens one complaint
            code = vault.new_code()
            filer = AnonFiler(vault.verifier(code))
            db.add(AnonymousAccess(verifier=filer.verifier))
            db.flush()
        pv = {**START, "mode": privacy.ANONYMOUS if isinstance(user, AnonFiler) else privacy.CONFIDENTIAL if part["sensitive"] else mode, "auto": part["sensitive"] and mode == privacy.NORMAL,
              "topics": sorted(part["topics"]), "words": entry["privacy"]["words"] if part["sensitive"] else []}
        inside = pv["mode"] != privacy.NORMAL
        with privacy.inside(inside), hide_text(True):
            o = dialogue.open_part(get_llm(), part, talk.lang, earlier=talk.earlier, signals=prev["signals"] if prev else None, **ctx)
        same_id = n == 0 and (part["sensitive"] or not mixed)  # the first number and trace also belong to the private words: an ordinary part gets new ones
        new_id, trace = (draft_id, entry["trace_id"]) if same_id else (f"DRAFT-{uuid.uuid4().hex[:16]}", uuid.uuid4().hex)
        o.talk.last_id = client_id if same_id else None
        e = {"text": "\n".join(o.talk.raw), "draft": o.draft, "signals": o.signals, "trace_id": trace, "degraded": False, "talk": o.talk, "privacy": pv, "photo": None if part["sensitive"] else _photo_part(entry.get("photo"), part)}
        if part["sensitive"]:
            o.notes = [say("emergency", talk.lang), *[x for x in o.notes if x != say("emergency", talk.lang)]]
        made.append((new_id, e, o, code, filer))
    if draft_id not in [m[0] for m in made] and (row := db.get(SavedDraft, draft_id)):
        db.delete(row)
        db.execute(delete(DraftEvent).where(DraftEvent.draft_id == draft_id))
        db.flush()
    for new_id, e, _, _, filer in made:
        _save(db, new_id, filer, e)
    first_id, first, o, _, _ = made[0]
    if len(made) > 1:
        o.notes.insert(0, say("split_first", talk.lang))
    return {**_draft_response(db, first_id, first, o), "queue": [{"draft_id": i, "private": _is_private(e), "code": code} for i, e, _, code, _ in made[1:]]}


def _photo_department(entry: dict) -> str | None:
    """Where the confirmed photo points to, when it points to one department only. Used as a cross-check, never to route."""
    photo = entry.get("photo") or {}
    found = {p["department_id"] for p in photo.get("problems", []) if p["code"] in photo["chosen"]}
    return found.pop() if len(found) == 1 and not _is_private(entry) else None


def _photo_part(photo: dict | None, part: dict) -> dict | None:
    """Only what the photo says about this one complaint."""
    fam = issue_decomposition.FAMILY.get(part.get("topic") or "")
    mine = [p for p in (photo or {}).get("problems", []) if p["family"] == fam or (p["family"], fam) in (("standing", "water"), ("standing", "drain"), ("bridge", "road"))]
    return {**photo, "problems": mine, "chosen": [p["code"] for p in mine if p["code"] in photo["chosen"]], "objects": []} if photo and mine else photo


class DraftEdit(BaseModel):
    draft: IntakeDraft


class PrivacyIn(BaseModel):
    mode: Literal["NORMAL", "CONFIDENTIAL"]


@router.put("/drafts/{draft_id}/privacy")
def choose_privacy(draft_id: str, body: PrivacyIn, db: Session = Depends(get_db), user: Filer = Depends(require_filer)):
    with _lock_for(draft_id):
        row = _own(db, draft_id, user)
        if row is None or row.grievance_id:
            raise HTTPException(404, "Draft not found")
        entry = _load(db, row)
        if isinstance(user, AnonFiler):
            raise HTTPException(409, "This complaint is anonymous. It has no account that it could go back to.")
        if body.mode == privacy.NORMAL and (entry["privacy"]["topics"] or entry["talk"].private):
            raise HTTPException(409, {"code": "stays_protected", "message": "A complaint about this subject is always protected"})
        entry["privacy"] = {**entry["privacy"], "mode": body.mode, "auto": False}
        _save(db, draft_id, user, entry, None)
        return _draft_response(db, draft_id, entry)


@router.post("/drafts/{draft_id}/anonymous")
def make_anonymous(draft_id: str, db: Session = Depends(get_db), user: Filer = Depends(require_filer)):
    """Move an unfinished complaint out of the account. The new draft has another number and trace, and nothing records where it came from."""
    if isinstance(user, AnonFiler):
        raise HTTPException(409, "This complaint is already anonymous")
    with _lock_for(draft_id):
        row = _own(db, draft_id, user)
        if row is None or row.grievance_id:
            raise HTTPException(404, "Draft not found")
        entry = _load(db, row)
        code = vault.new_code()
        filer = AnonFiler(vault.verifier(code))
        db.add(AnonymousAccess(verifier=filer.verifier))
        db.delete(row)
        db.execute(delete(DraftEvent).where(DraftEvent.draft_id == draft_id))
        db.flush()
        entry["privacy"] = {**entry["privacy"], "mode": privacy.ANONYMOUS, "auto": False}
        entry["trace_id"] = uuid.uuid4().hex
        new_id = f"DRAFT-{uuid.uuid4().hex[:16]}"
        _save(db, new_id, filer, entry)
        return {"code": code, **_draft_response(db, new_id, entry)}


@router.get("/drafts")
def my_drafts(db: Session = Depends(get_db), user: Filer = Depends(require_filer)):
    """Unfinished complaints of this citizen, newest first."""
    rows = db.scalars(select(SavedDraft).where(_drafts_of(user), SavedDraft.grievance_id.is_(None)).order_by(SavedDraft.updated_at.desc())).all()
    # the list may be open on a shared screen: a private draft shows no words
    return [{"id": r.id, "text": None if r.owner_key else r.data["draft"]["description_original"][:140], "private": r.owner_key is not None, "urgent": r.urgent,
             "needs_answer": bool(_data(r)["draft"].get("follow_up_question")), "updated_at": iso(r.updated_at), "reminder": r.reminded_at is not None} for r in rows]


@router.get("/drafts/{draft_id}/history")
def draft_history(draft_id: str, db: Session = Depends(get_db), user: Filer = Depends(require_filer)):
    """When this complaint was saved, sent and sent again. Only for the citizen who wrote it."""
    if _own(db, draft_id, user) is None:
        raise HTTPException(404, "Draft not found")
    return draft_log.history(db, draft_id=draft_id)


@router.get("/drafts/{draft_id}")
def resume_draft(draft_id: str, db: Session = Depends(get_db), user: Filer = Depends(require_filer)):
    row = _own(db, draft_id, user)
    if row is None:
        raise HTTPException(404, "Draft not found")
    if row.grievance_id:
        raise HTTPException(409, {"code": "already_filed", "id": row.grievance_id, "message": f"Already registered as {row.grievance_id}"})
    draft_log.log(db, draft_id, "DRAFT_RESUMED")
    row.reminded_at = None
    db.commit()
    return _draft_response(db, draft_id, _load(db, row))


@router.put("/drafts/{draft_id}")
def edit_draft(draft_id: str, body: DraftEdit, db: Session = Depends(get_db), user: Filer = Depends(require_filer)):
    """Keep the citizen's own changes. The safety findings of the first reading stay."""
    row = _own(db, draft_id, user)
    if row is None or row.grievance_id:
        raise HTTPException(404, "Draft not found")
    entry, d = _load(db, row), body.draft
    d.description_original = mask_pii(d.description_original)[0][:5000]
    entry = _confirmed(db, entry, d)
    if problem := dialogue.check(d, entry["talk"], entry["draft"], **_check_context(db)):
        entry["talk"] = dialogue.reopen(entry["talk"], d, *problem)
        entry["draft"] = _from_talk(entry["talk"], entry["draft"])
    else:
        entry["talk"], entry["draft"] = dialogue.apply_edit(entry["talk"], d, entry["draft"]), d
    _save(db, draft_id, user, entry, "DRAFT_EDITED")
    return {"saved": True, **_draft_response(db, draft_id, entry)}


def _check_context(db: Session) -> dict:
    c = _context(db)
    return {"localities": c["localities"], "names": c["names"]}


def _confirmed(db: Session, entry: dict, d: IntakeDraft) -> dict:
    """Bring the citizen's version in line: safety findings stay, and an edited description also changes its English form."""
    server: IntakeDraft = entry["draft"]
    d.sensitive_hint = d.sensitive_hint or server.sensitive_hint
    d.asks_to_bypass_rules = d.asks_to_bypass_rules or server.asks_to_bypass_rules
    if " ".join(d.description_original.split()) != " ".join(server.description_original.split()):
        lang = detect_language(d.description_original)
        d.description_en = d.description_original if lang == "en" else english_keywords(d.description_original, lang)
    else:
        d.description_en = server.description_en
    return entry


def _from_talk(t: Talk, d: IntakeDraft) -> IntakeDraft:
    original, english = dialogue.describe(t)
    return d.model_copy(update={"description_original": original, "description_en": english, "taluka": t.taluka, "locality": t.locality, "landmark": t.landmark,
                                "missing_fields": t.missing(), "follow_up_question": dialogue.ask_again(t)[1]})


@router.delete("/drafts/{draft_id}", status_code=204)
def delete_draft(draft_id: str, db: Session = Depends(get_db), user: Filer = Depends(require_filer)):
    row = _own(db, draft_id, user)
    if row is not None and row.grievance_id is None:
        db.delete(row)
        draft_log.log(db, draft_id, "DISCARDED")
        db.commit()


def _finish(db: Session, g: Grievance, intake: dict) -> None:
    """Run the agents for a filed complaint. Also continues one that was interrupted half-way."""
    if g.ai_details:
        return
    if g.gate_decision is None:
        fields = policy.active(db).fields
        known = {k: v for k, v in (intake.get("answers") or {}).items() if k in fields and not fields[k].problem({k: v})}
        if known and not g.answers:
            g.answers = known  # said in the conversation: the policy questions do not ask it again
        run_pipeline(db, get_llm(), g.id, intake)  # private cases: without external AI (agents/graph.py)
    elif g.gate_decision == "AUTO_ROUTE" and g.status == "ASSIGNED":
        with privacy.inside(privacy.stays_inside(g)):
            issue_held(db, get_llm(), g)  # sends nothing when there already is a work order
    elif g.status in ("SUBMITTED", "CLASSIFIED"):  # stopped between the decision and the action: a person continues
        g.gate_decision, g.gate_rule, g.gate_reason = "HUMAN_REVIEW", "R0_PIPELINE_ERROR", "Processing was interrupted; an officer must continue this case."
        change_status(db, g, "IN_REVIEW", "SYSTEM", note=g.gate_reason)
    if not g.ai_details:
        g.ai_details = {"errors": ["Processing was interrupted and then continued"]}
    db.commit()


def finish_interrupted(db: Session) -> int:
    """Complaints that were saved while the server stopped, and whose citizen never retried."""
    n = 0
    for row in list(db.scalars(select(SavedDraft).where(SavedDraft.updated_at <= utcnow() - timedelta(minutes=10)))):
        if not (intake := _data(row).get("intake")):
            continue
        with _lock_for(row.id):
            if g := db.scalar(select(Grievance).where(Grievance.submission_key == row.id)):
                _finish(db, g, intake)
                draft_log.log(db, row.id, "RECOVERED", "by the background job", gid=g.id)
                _filed(db, row, g)
                n += 1
    return n


def _filed(db: Session, row: SavedDraft, g: Grievance) -> None:
    """The complaint keeps its own record, so the draft text is not stored a second time."""
    row.grievance_id, row.updated_at = g.id, utcnow()
    if privacy.is_private(g) and row.owner_key is None:  # sealed after its category was known: the draft must not name the account either
        row.owner_key, row.user_id = vault.owner_key(row.user_id), 0
    _put(row, {"draft": {}})
    db.commit()


def _registered(db: Session, g: Grievance) -> dict:
    db.refresh(g)
    cat = db.get(Category, g.category_id) if g.category_id else None
    lang = g.language if g.language in REGISTERED else "en"
    safe_mode = bool(g.sensitive_signal or (cat and cat.sensitive)) and bool(privacy.topics_of(g) or (cat and cat.sensitive))
    return {
        "message": REGISTERED[lang].format(id=g.id),
        "safe_mode": safe_mode,
        "helpline_message": helpline_message(lang) if safe_mode else None,
        "grievance": grievance_view(g, cat),
        "questions": questions.pending(db, g, lang),
        "why": why_card(g.id, db),
    }


class SupportIn(BaseModel):
    draft_id: str


@router.post("/support")
def support(body: SupportIn, db: Session = Depends(get_db), user: Filer = Depends(require_filer)):
    """The citizen adds what they know to the problem that is already reported, instead of a complaint of their own. The match is made here
    again, so a caller can neither choose a complaint nor learn which one it was."""
    if isinstance(user, AnonFiler):
        raise HTTPException(409, "An anonymous report is always registered on its own")
    with _lock_for(body.draft_id):
        if done := db.scalar(select(Support).where(Support.source == body.draft_id, Support.user_id == user.id)):
            return {"added": True, "problem": view(db, db.get(Grievance, done.grievance_id), None)}
        row = _own(db, body.draft_id, user)
        if row is None or row.grievance_id:
            raise HTTPException(404, "Draft expired or unknown; please start again")
        entry = _load(db, row)
        d, t = entry["draft"], entry["talk"]
        if t.expected is not None or d.sensitive_hint or _is_private(entry):
            raise HTTPException(409, "This report cannot be added to another one")
        found = find_match(db, description_en=d.description_en, taluka=d.taluka, locality=d.locality, text=d.description_original, landmark=d.landmark)
        if not found:
            raise HTTPException(409, {"code": "no_match", "message": "The earlier problem is finished in the meantime; please send your own report"})
        g = found[0]
        text = genuine_part(mask_pii(d.description_original)[0])[:1000]
        db.add(Support(grievance_id=g.id, user_id=user.id, text=text, source=row.id))
        db.delete(row)
        if g.incident_id:
            db.flush()
            duplicate.describe(db, db.get(Incident, g.incident_id))
        append_audit(db, actor="CITIZEN", tool="add_support", record_id=g.id, trace_id=g.trace_id, summary="Another citizen added information to this problem instead of registering it again")
        db.commit()
        return {"added": True, "problem": view(db, g, t.lang)}


@router.get("/following")
def following(lang: str = "mr", db: Session = Depends(get_db), user: Filer = Depends(require_filer)):
    """Progress of the problems this citizen added information to. Never the other citizen's words, ID or name."""
    if isinstance(user, AnonFiler):
        return []
    out = []
    for x in db.scalars(select(Support).where(Support.user_id == user.id).order_by(Support.id.desc()).limit(20)):
        g = db.get(Grievance, x.grievance_id)
        if privacy.is_protected(g, db.get(Category, g.category_id) if g.category_id else None):
            continue  # it became a protected case later
        out.append({"id": x.id, "text": x.text, "at": iso(x.at), **view(db, g, lang)})
    return out


@router.post("/submit", status_code=201)
def submit(body: SubmitIn, db: Session = Depends(get_db), user: Filer = Depends(require_filer)):
    if settings.require_phone_verification and not user.phone_verified:
        raise HTTPException(403, {"code": "verify_phone", "message": "Please verify your mobile number first"})
    with _lock_for(body.draft_id):  # a retry waits here until the first request is done
        return _submit(body, db, user)


def _submit(body: SubmitIn, db: Session, user: Filer) -> dict:
    row = _own(db, body.draft_id, user)
    if row is None:
        raise HTTPException(404, "Draft expired or unknown; please start again")
    if g := db.scalar(select(Grievance).where(Grievance.submission_key == body.draft_id)):
        if not row.grievance_id:  # the first request stopped half-way
            _finish(db, g, _data(row)["intake"])
            draft_log.log(db, row.id, "RECOVERED", "by sending it again", gid=g.id)
            _filed(db, row, g)
        else:
            draft_log.log(db, row.id, "RETRY", gid=g.id)
            db.commit()
        return _registered(db, g)
    limit(f"submit:{user.id}", 15, 3600, "You have filed many complaints in the last hour. Please try again later.")
    entry = _load(db, row)
    server_draft: IntakeDraft = entry["draft"]
    d = body.draft  # citizen-confirmed (possibly edited) version
    edited = " ".join(d.description_original.split()) != " ".join(server_draft.description_original.split())
    entry = _confirmed(db, entry, d)
    talk: Talk = entry["talk"]
    if problem := dialogue.check(d, talk, server_draft, **_check_context(db)):
        entry["talk"] = dialogue.reopen(talk, d, *problem)
        entry["draft"] = _from_talk(entry["talk"], server_draft)
        _save(db, row.id, user, entry, "NOT_COMPLETE")
        append_audit(db, actor="AI_SYSTEM", agent="IntakeAgent", model="readiness-check-v1", confidence=1.0, tool="readiness_check", record_id=row.id, outcome="BLOCKED",
                     trace_id=entry["trace_id"], summary=f"Not registered yet: {problem[0]} is {problem[1]}; the citizen is asked again")
        db.commit()
        elsewhere = outside_view(entry["talk"]) if entry["talk"].outside else {"code": "needs_clarification", "message": entry["draft"].follow_up_question or "Please complete the complaint"}
        raise HTTPException(422, {"field": problem[0], "reason": problem[1], **elsewhere, "draft": _draft_response(db, row.id, entry)})
    if body.spot and place.locate(body.spot.lat, body.spot.lng, body.spot.accuracy)["district"] == "outside":
        # "the problem is here", and here is not in the district. Where the citizen is at the moment does not matter: the app only sends a confirmed place
        raise HTTPException(422, {"field": "location", "reason": "outside", **area.OutsideArea("This position").detail, "message": say("outside_unnamed", talk.lang), "draft": _draft_response(db, row.id, entry)})
    edited_text = f"{d.description_original} {d.description_en}"
    sensitive_terms = sorted(set(entry["signals"]["sensitive_terms"]) | set(sensitive_matches(edited_text)))
    injection_terms = list(dict.fromkeys(entry["signals"]["injection_terms"] + injection_matches(edited_text)))

    intake = {
        "description_en": genuine_part(mask_pii(d.description_en)[0]), "category_guess": d.category_guess,
        "affected": d.affected, "vulnerable_groups": list(d.vulnerable_groups),
        "sensitive_hint": d.sensitive_hint or server_draft.sensitive_hint,
        "asks_to_bypass_rules": d.asks_to_bypass_rules or server_draft.asks_to_bypass_rules,
        "sensitive_terms": sensitive_terms, "injection_terms": injection_terms, "refused": entry["signals"].get("refused"),
        "pii_masked": entry["signals"].get("pii_masked"),
        "needs_person": "the citizen's words were not fully understood" if talk.human else
                        "the citizen says that the water tank is private: check whether the district is responsible" if (entry.get("photo") or {}).get("answer") == "private_yes" else None,
        "photo_department": _photo_department(entry),
        "different": body.different, "relationship": talk.relation, "actions": issue_decomposition.actions_for(d.description_original) if talk.relation in ("single", "same_problem") else [],
        "answers": {k: v for k, v in (("landmark", d.landmark), ("days_seen", talk.days)) if v},
    }
    if _is_private(entry):
        intake["description_en"] = mask_buildings(intake["description_en"])  # the agents write their summaries from this
    # The original words stay on record; when the citizen rewrote the description, their version comes first.
    raw = (f"{d.description_original}\n" if edited or not entry["text"].strip() else "") + entry["text"]
    _put(row, {**_data(row), "intake": intake})  # saved with the case, so an interrupted one can be finished
    try:
        g = create_grievance_record(db, GrievanceCreate(
            raw_text=raw.strip()[:5000], language=d.language if d.language in ("mr", "hi", "en") else "auto",
            channel=body.channel, contact=None if _is_private(entry) else (body.contact or "").strip() or user.phone, taluka=d.taluka, locality=d.locality,
            description=genuine_part(d.description_en), urgency=d.urgency, affected=d.affected,
            audio_url=body.audio_url, image_before=body.image_before, trace_id=entry["trace_id"],
        ), run_gate=False, user_id=user.id if not _is_private(entry) else None, submission_key=row.id,
            private=Private(entry["privacy"]["mode"], user, entry["privacy"]["words"], (body.contact or "").strip() or None) if _is_private(entry) else None, spot=body.spot)  # only this citizen can track, confirm or dispute it
    except IntegrityError:  # another server process filed the same draft first
        db.rollback()
        return _registered(db, db.scalar(select(Grievance).where(Grievance.submission_key == body.draft_id)))
    g.sentiment = d.sentiment
    if not _is_private(entry):
        g.visual = entry.get("photo")
    draft_log.log(db, row.id, "SUBMITTED", f"It arrived at attempt {body.attempts}" if body.attempts > 1 else "", gid=g.id)
    db.commit()
    _finish(db, g, intake)
    _filed(db, row, g)
    return _registered(db, g)
