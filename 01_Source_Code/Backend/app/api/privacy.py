"""Anonymous reporting, the mailbox between citizen and officers, and the one controlled way to open a protected identity."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.auth import AnonFiler, Filer, note_claims, owned_grievance, require_filer, require_officer
from app.config import settings
from app.db.models import Alert, AnonymousAccess, CaseMessage, Grievance, IdentityAccess, Notification, Photo, ProtectedIdentity, User
from app.db.session import get_db
from app.services import privacy, ratelimit, vault
from app.services.access import Who, case_grievance, require_scope
from app.services.audit_chain import append_audit
from app.services.clean_json import CleanJSON
from app.services.pii import mask_buildings, mask_pii
from app.services.security import log_refused
from app.services.untrusted import split_instructions
from app.utils import iso

router = APIRouter(prefix="/api", tags=["privacy"], default_response_class=CleanJSON)


# ---------- anonymous complaints ----------
@router.post("/private/start", status_code=201)
def start(request: Request, db: Session = Depends(get_db)):
    """A new private code. It is shown to the citizen once; the server keeps only its hash. An Authorization header is not even read."""
    ratelimit.limit(f"private-start:{ratelimit.client_ip(request)}", 30, 3600)
    code = vault.new_code()
    db.add(AnonymousAccess(verifier=vault.verifier(code)))
    db.commit()
    return {"code": code}


@router.get("/private/case")
def my_case(filer: Filer = Depends(require_filer), db: Session = Depends(get_db)):
    """The complaint a private code belongs to (null while it is not sent yet)."""
    if not isinstance(filer, AnonFiler):
        raise HTTPException(401, {"code": "bad_private_code", "message": "This private code is not known"})
    return {"id": privacy.anonymous_case(db, filer.verifier)}


# ---------- mailbox ----------
class MessageIn(BaseModel):
    text: str = Field(min_length=2, max_length=2000)


def _thread(db: Session, gid: str) -> list[dict]:
    out = [{"from": "citizen", "text": m.text, "at": iso(m.at)} for m in db.scalars(select(CaseMessage).where(CaseMessage.grievance_id == gid))]
    out += [{"from": "office", "text": n.message, "at": iso(n.created_at)} for n in
            db.scalars(select(Notification).where(Notification.grievance_id == gid, Notification.event == "officer_reply", Notification.channel == "in_app"))]
    return sorted(out, key=lambda x: x["at"])


@router.get("/me/complaints/{gid}/messages")
def read_messages(gid: str, filer: Filer = Depends(require_filer), db: Session = Depends(get_db)):
    return _thread(db, owned_grievance(db, filer, gid).id)


@router.post("/me/complaints/{gid}/messages", status_code=201, dependencies=[Depends(note_claims)])
def write_message(gid: str, body: MessageIn, filer: Filer = Depends(require_filer), db: Session = Depends(get_db)):
    ratelimit.limit(f"message:{filer.id}", 20, 3600)
    g = owned_grievance(db, filer, gid)
    text = mask_pii(body.text.strip())[0]
    if privacy.is_private(g):
        text = mask_buildings(text)
    log_refused(db, g, split_instructions(text)[1], "message")
    db.add(CaseMessage(grievance_id=g.id, text=text))
    if db.scalar(select(Alert.id).where(Alert.grievance_id == g.id, Alert.type == "CITIZEN_MESSAGE", Alert.acknowledged.is_(False))) is None:
        db.add(Alert(type="CITIZEN_MESSAGE", grievance_id=g.id, message=f"{g.id}: the citizen wrote a message. Open the case to read and answer it."))
    append_audit(db, actor="CITIZEN", tool="message", record_id=g.id, trace_id=g.trace_id, summary="The citizen wrote a message in the case")
    return _thread(db, g.id)


@router.get("/grievances/{gid}/mailbox")
def mailbox(gid: str, who: Who = Depends(require_officer), db: Session = Depends(get_db)):
    g = case_grievance(db, who, gid)
    for m in db.scalars(select(CaseMessage).where(CaseMessage.grievance_id == g.id, CaseMessage.seen_by.is_(None))):
        m.seen_by = who.username
    for a in db.scalars(select(Alert).where(Alert.grievance_id == g.id, Alert.type == "CITIZEN_MESSAGE", Alert.acknowledged.is_(False))):
        a.acknowledged = True
    db.commit()
    return _thread(db, g.id)


# ---------- opening a protected identity ----------
class RevealIn(BaseModel):
    purpose: Literal["CONTACT_FOR_SAFETY", "INVESTIGATION", "LEGAL_DUTY", "CITIZEN_ASKED"]
    reason: str = Field(min_length=10, max_length=500)


def _allowed(db: Session, who: Who, gid: str, body: RevealIn, what: str) -> Grievance:
    """Three conditions: a personal permission, responsibility for this case, a written reason. The entry is saved before anything is shown."""
    action = f"open protected {what.lower()}"
    g = case_grievance(db, who, gid, action)
    require_scope(who.can_view_identity and not who.service, "You do not have the permission to open protected identities", db=db, who=who, action=action, g=g)
    reason = mask_pii(" ".join(body.reason.split()))[0]
    if len(reason) < 10:
        raise HTTPException(422, "Write why you need it (at least 10 characters)")
    db.add(IdentityAccess(grievance_id=g.id, officer=who.username, purpose=body.purpose, reason=reason, what=what))
    append_audit(db, actor="HUMAN_OFFICER", agent=who.username, tool="open_identity", record_id=g.id, trace_id=g.trace_id,
                 policy_rule="IDENTITY_ACCESS: permission + responsible for the case + written reason", summary=f"Opened the protected {what.lower()} ({body.purpose}): {reason}")
    return g


@router.post("/grievances/{gid}/identity", response_class=Response)
def open_identity(gid: str, body: RevealIn, who: Who = Depends(require_officer), db: Session = Depends(get_db)):
    from fastapi.responses import JSONResponse  # the one answer that is not masked

    g = _allowed(db, who, gid, body, "IDENTITY")
    sealed = db.get(ProtectedIdentity, g.id)
    data = vault.unseal(sealed.sealed) if sealed else {}
    if not sealed and g.user_id and (u := db.get(User, g.user_id)):
        data = {"name": u.name, "phone": u.phone, "contact": g.contact}
    return JSONResponse({"mode": privacy.mode_of(g), "name": data.get("name"), "phone": data.get("phone"), "contact": data.get("contact"), "words": data.get("words") or [],
                         "note": "This complaint is anonymous: nobody's identity is stored." if g.privacy_mode == privacy.ANONYMOUS else None}, headers={"Cache-Control": "no-store"})


@router.post("/grievances/{gid}/photos/{pid}/original", response_class=Response)
def open_original(gid: str, pid: str, body: RevealIn, who: Who = Depends(require_officer), db: Session = Depends(get_db)):
    """The photo as it was sent, with its time and position. Kept encrypted, for confidential complaints only."""
    p, path = db.get(Photo, pid), settings.upload_dir / f"{pid}.orig"
    if p is None or p.grievance_id != gid or not path.is_file():
        case_grievance(db, who, gid)
        raise HTTPException(404, "No original is kept for this photo")
    _allowed(db, who, gid, body, "PHOTO")
    return Response(vault.unseal_bytes(path.read_bytes()), media_type="application/octet-stream",
                    headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Content-Disposition": f'attachment; filename="{gid}-original"'})


@router.get("/grievances/{gid}/identity/log")
def identity_log(gid: str, who: Who = Depends(require_officer), db: Session = Depends(get_db)):
    """Who opened it, when and why."""
    g = case_grievance(db, who, gid)
    return [{"at": iso(a.at), "officer": a.officer, "purpose": a.purpose, "reason": a.reason, "what": a.what} for a in privacy.viewings(db, g.id)]
