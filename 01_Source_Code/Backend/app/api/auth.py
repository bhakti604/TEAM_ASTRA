"""Access control.

Two kinds of signed-in user, each with its own session token (see app.services.passwords):

- citizen: registers / signs in with a mobile number and password (POST /api/auth/register, /api/auth/login).
  Needed to file, track, confirm or dispute a complaint, and only for their OWN complaints.
- officer: an individual account made by an administrator (app/api/officers.py), limited to a department and
  optionally some talukas; or the bootstrap administrator from ADMIN_USERNAME / ADMIN_PASSWORD_HASH. ALWAYS
  enforced. Who acted is taken from this session, never from the request body.

The token is sent as `Authorization: Bearer <token>` (or `X-Officer-Token` for the admin console, and
`?token=` for the browser's EventSource, which cannot send headers). A citizen token never opens the console.
"""
import hmac
import re
from dataclasses import dataclass
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import AnonymousAccess, Category, Grievance, Officer, User
from app.db.session import get_db
from app.services import escalation, phone_codes, privacy, ratelimit, security, vault
from app.services.access import Who, require_scope
from app.services.messages import status_label
from app.services.pii import citizen_ref
from app.services.passwords import hash_password, make_token, read_token, verify_password, version_of
from app.utils import iso, utcnow


def _bearer(authorization: str | None) -> str:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return ""


def _citizen_ref(db: Session, data: dict | None) -> str | None:
    """Masked reference of the citizen a valid token belongs to, for the security log."""
    if not data or data.get("role") != "citizen":
        return None
    u = db.get(User, int(data["sub"]))
    return citizen_ref(u.phone) if u and data.get("v", "") == version_of(u.password_hash) else None


def officer_for(db: Session, given: str) -> Who | None:
    """The officer a token belongs to. The account is read from the database every time, so deactivating an officer or
    changing a password ends their sessions at once."""
    data = read_token(given) if given else None
    if data and data.get("role") == "officer":
        sub, v = data.get("sub", ""), data.get("v", "")
        if settings.admin_username and sub == settings.admin_username and v == version_of(settings.admin_password_hash):
            return Who(username=sub, name=sub, role="ADMIN")
        o = db.scalar(select(Officer).where(Officer.username == sub, Officer.active.is_(True)))
        if o and v == version_of(o.password_hash):
            return Who(username=o.username, name=o.name, role=o.role, department_id=o.department_id, talukas=list(o.talukas or []), level=o.level, can_view_identity=bool(o.can_view_identity))
    extra = settings.officer_access_token
    if extra and given and hmac.compare_digest(given.encode(), extra.encode()):
        return Who(username="service-token", name="Service token", role="ADMIN", service=True)
    return None


def citizen_for(db: Session, given: str) -> User | None:
    data = read_token(given) if given else None
    if not data or data.get("role") != "citizen":
        return None
    user = db.get(User, int(data["sub"]))
    return user if user is not None and data.get("v", "") == version_of(user.password_hash) else None


def require_officer(request: Request, authorization: str | None = Header(default=None),
                    x_officer_token: str | None = Header(default=None),
                    token: str | None = Query(default=None, include_in_schema=False),
                    db: Session = Depends(get_db)) -> Who:
    """The signed-in officer."""
    given = _bearer(authorization) or x_officer_token or token or ""
    if who := officer_for(db, given):
        return who
    if ref := _citizen_ref(db, read_token(given) if given else None):  # a signed-in citizen on an officer page; strangers without an account are not logged
        security.denied(db, category="UNAUTHORIZED_ACCESS", actor="CITIZEN", actor_ref=ref, action=_route(request), reason="A citizen account cannot use officer functions")
    raise HTTPException(401, "Admin sign-in required")


def _route(request: Request) -> str:
    """'GET /api/audit-logs': the route pattern, never the query string (it can hold a token)."""
    return f"{request.method} {getattr(request.scope.get('route'), 'path', request.url.path)}"


def require_admin(request: Request, who: Who = Depends(require_officer), db: Session = Depends(get_db)) -> Who:
    require_scope(who.is_admin, db=db, who=who, action=_route(request))
    return who


def require_district(request: Request, who: Who = Depends(require_officer), db: Session = Depends(get_db)) -> Who:
    require_scope(who.sees_district, "Only administrators and the coordination cell can see district-wide data", db=db, who=who, action=_route(request))
    return who


def require_citizen(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> User:
    if (user := citizen_for(db, _bearer(authorization))) is None:
        raise HTTPException(401, "Please sign in to continue")
    return user


@dataclass(frozen=True)
class AnonFiler:
    """Somebody with a private code instead of an account. Nothing here says who they are."""
    verifier: str
    phone = None
    phone_verified = True

    @property
    def id(self) -> str:  # only for request limits and locks, which live in memory
        return "private:" + self.verifier[:16]


Filer = User | AnonFiler
CODE_HEADER = "X-Private-Code"  # never in a URL: addresses end up in history, logs and analytics


def anon_for(request: Request, db: Session, code: str) -> AnonFiler:
    """Wrong codes are counted per address, in memory only. The answer is the same whether a code is malformed or unknown."""
    _check_rate(request, "private-code")
    v = vault.verifier(code)
    if v is None or db.get(AnonymousAccess, v) is None:
        _record_fail(request, "private-code")
        raise HTTPException(401, {"code": "bad_private_code", "message": "This private code is not known"})
    return AnonFiler(v)


def require_filer(request: Request, authorization: str | None = Header(default=None), x_private_code: str | None = Header(default=None),
                  db: Session = Depends(get_db)) -> Filer:
    """Whoever files or follows a complaint: an account, or a private code. With a code the account is not even looked at."""
    if x_private_code:
        return anon_for(request, db, x_private_code)
    return require_citizen(authorization, db)


# Identity, role and routing are never read from a citizen's request. Someone who sends them anyway is trying something.
CLAIMS = {"role", "roles", "is_admin", "admin", "actor", "officer_id", "user_id", "permissions", "is_officer", "level", "status", "assigned_dept", "department_id", "gate_decision",
          "assignee", "priority_score", "policy_version"}


async def note_claims(request: Request, authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> None:
    """The fields are ignored by every citizen endpoint; this only records the attempt."""
    if request.headers.get(CODE_HEADER):  # an anonymous request is never connected to the account that may be signed in
        authorization = None
    if request.method == "GET" or "json" not in request.headers.get("content-type", ""):
        return
    try:
        body = await request.json()
    except ValueError:
        return
    if not isinstance(body, dict):
        return
    claimed = sorted((set(body) | set(body["draft"] if isinstance(body.get("draft"), dict) else ())) & CLAIMS)
    if claimed:
        ref = _citizen_ref(db, read_token(_bearer(authorization)) if authorization else None)
        security.denied(db, category="ROLE_SPOOF", event_type="ROLE_SPOOF", actor="CITIZEN" if ref else "ANONYMOUS", actor_ref=ref, action=_route(request),
                        reason=f"The request claimed {', '.join(claimed)}. Ignored: identity and permissions come from the signed-in account only.")


def owned_grievance(db: Session, user: Filer, gid: str) -> Grievance:
    """The citizen's own complaint, else 404 (never reveal that someone else's complaint exists)."""
    g = db.get(Grievance, gid.strip().upper())
    mine = g is not None and (privacy.anonymous_case(db, user.verifier) == g.id if isinstance(user, AnonFiler) else privacy.owns(db, user, g))
    if not mine:
        raise HTTPException(404, "No complaint with this number in your account")
    return g


# ---------- brute-force protection ----------
# 8 failures per 15 minutes for one account FROM ONE ADDRESS, and 40 failures for one address in total. Counting an
# account across all addresses would let any stranger lock the real officer out.
WINDOW_S, MAX_FAILS, MAX_FAILS_IP = 15 * 60, 8, 40


def _check_rate(request: Request, account: str = "") -> None:
    ip = ratelimit.client_ip(request)
    if ratelimit.count(f"fail:{ip}:{account}", WINDOW_S) >= MAX_FAILS or ratelimit.count(f"fail:{ip}", WINDOW_S) >= MAX_FAILS_IP:
        raise HTTPException(429, "Too many failed attempts. Please wait 15 minutes and try again.")


def _record_fail(request: Request, account: str = "") -> None:
    ip = ratelimit.client_ip(request)
    ratelimit.hit(f"fail:{ip}")
    if account:
        ratelimit.hit(f"fail:{ip}:{account}")


# Verified against when the account does not exist, so response time does not reveal which accounts exist.
_DUMMY_HASH = hash_password("no-such-account")


# ---------- routes ----------
router = APIRouter(prefix="/api", tags=["auth"])
PHONE = re.compile(r"^[6-9]\d{9}$")


def _norm_phone(v: str) -> str:
    digits = re.sub(r"\D", "", v or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if not PHONE.match(digits):
        raise ValueError("Enter a valid 10-digit Indian mobile number")
    return digits


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    phone: str
    password: str = Field(min_length=8, max_length=128)

    _phone = field_validator("phone")(lambda cls, v: _norm_phone(v))

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("Enter your name")
        return v


class LoginIn(BaseModel):
    phone: str
    password: str = Field(min_length=1, max_length=128)

    _phone = field_validator("phone")(lambda cls, v: _norm_phone(v))


class OfficerLoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)


def _me(u: User) -> dict:
    return {"name": u.name, "phone_masked": f"{u.phone[:2]}******{u.phone[-2:]}", "phone_verified": bool(u.phone_verified)}


def _citizen_session(u: User) -> dict:
    return {"token": make_token(str(u.id), "citizen", settings.citizen_session_hours, version_of(u.password_hash)), "user": _me(u)}


@router.post("/auth/register", status_code=201, dependencies=[Depends(note_claims)])
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    ratelimit.limit(f"register:{ratelimit.client_ip(request)}", 20, 3600)
    if db.scalar(select(User).where(User.phone == body.phone)):
        raise HTTPException(409, "This mobile number already has an account. Please sign in.")
    u = User(name=body.name, phone=body.phone, password_hash=hash_password(body.password))
    db.add(u)
    db.commit()
    db.refresh(u)
    return _citizen_session(u)


@router.post("/auth/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    _check_rate(request, "phone:" + body.phone)
    u = db.scalar(select(User).where(User.phone == body.phone))
    if not verify_password(body.password, u.password_hash if u else _DUMMY_HASH) or u is None:
        _record_fail(request, "phone:" + body.phone)
        raise HTTPException(401, "Wrong mobile number or password")
    return _citizen_session(u)


@router.get("/auth/me")
def me(user: User = Depends(require_citizen)):
    return _me(user)


# ---------- one-time codes: password reset and phone verification ----------
class CodeIn(BaseModel):
    phone: str
    purpose: Literal["reset", "verify"]

    _phone = field_validator("phone")(lambda cls, v: _norm_phone(v))


class ResetIn(BaseModel):
    phone: str
    code: str = Field(pattern=r"^\d{6}$")
    password: str = Field(min_length=8, max_length=128)

    _phone = field_validator("phone")(lambda cls, v: _norm_phone(v))


class VerifyIn(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")


@router.get("/auth/options")
def auth_options():
    """What the sign-in pages may offer. Codes need a real SMS / WhatsApp provider."""
    return {"phone_codes": phone_codes.available(), "require_phone_verification": settings.require_phone_verification}


@router.post("/auth/code", status_code=202)
def send_code(body: CodeIn, request: Request, db: Session = Depends(get_db)):
    if not phone_codes.available():
        raise HTTPException(503, {"code": "codes_unavailable", "message": "Text messages are not set up on this server. "
                                  "Please visit the grievance cell with an ID to reset your password."})
    ratelimit.limit(f"code:{ratelimit.client_ip(request)}", 10, 3600)
    ratelimit.limit(f"code:{body.phone}", 3, 900, "A code was sent recently. Please wait 15 minutes.")
    if db.scalar(select(User.id).where(User.phone == body.phone)):
        phone_codes.send(db, body.phone, body.purpose)
    return {"sent": True}  # the same answer for unknown numbers: never reveal who has an account


@router.post("/auth/reset")
def reset_password(body: ResetIn, request: Request, db: Session = Depends(get_db)):
    _check_rate(request, "reset:" + body.phone)
    u = db.scalar(select(User).where(User.phone == body.phone))
    if u is None or not phone_codes.check(db, body.phone, "reset", body.code):
        _record_fail(request, "reset:" + body.phone)
        raise HTTPException(400, "Wrong or expired code")
    u.password_hash = hash_password(body.password)  # also ends every old session (token version)
    u.phone_verified = True
    db.commit()
    return _citizen_session(u)


@router.post("/auth/verify/send", status_code=202)
def send_verify_code(request: Request, user: User = Depends(require_citizen), db: Session = Depends(get_db)):
    """Signed in: send a code to the account's own number (the browser never needs the full number)."""
    if not phone_codes.available():
        raise HTTPException(503, {"code": "codes_unavailable", "message": "Text messages are not set up on this server."})
    ratelimit.limit(f"code:{ratelimit.client_ip(request)}", 10, 3600)
    ratelimit.limit(f"code:{user.phone}", 3, 900, "A code was sent recently. Please wait 15 minutes.")
    if not phone_codes.send(db, user.phone, "verify"):
        raise HTTPException(502, "The code could not be sent. Please try again later.")
    return {"sent": True}


@router.post("/auth/verify")
def verify_phone(body: VerifyIn, request: Request, user: User = Depends(require_citizen), db: Session = Depends(get_db)):
    _check_rate(request, "verify:" + user.phone)
    if not phone_codes.check(db, user.phone, "verify", body.code):
        _record_fail(request, "verify:" + user.phone)
        raise HTTPException(400, "Wrong or expired code")
    u = db.get(User, user.id)
    u.phone_verified = True
    db.commit()
    return _me(u)


# ---------- officers ----------
@router.post("/auth/officer/login")
def officer_login(body: OfficerLoginIn, request: Request, db: Session = Depends(get_db)):
    name = body.username.strip()
    _check_rate(request, "officer:" + name.lower())
    is_boot = bool(settings.admin_username) and hmac.compare_digest(name.encode(), settings.admin_username.encode())
    o = None if is_boot else db.scalar(select(Officer).where(or_(Officer.username == name.lower(), Officer.email == name.lower())))
    stored = settings.admin_password_hash if is_boot else o.password_hash if o else ""
    if not verify_password(body.password, stored or _DUMMY_HASH) or not stored:
        _record_fail(request, "officer:" + name.lower())
        raise HTTPException(401, "Wrong username or password")
    if o is not None and not o.active:  # said only to somebody who knows the password
        raise HTTPException(401, "This account is switched off. An administrator can switch it on again on the Officers page.")
    if o is not None:
        o.last_login_at = utcnow()
        db.commit()
    who = Who(username=name, name=name, role="ADMIN") if is_boot else \
        Who(username=o.username, name=o.name, role=o.role, department_id=o.department_id, talukas=list(o.talukas or []), level=o.level, can_view_identity=bool(o.can_view_identity))
    return {"token": make_token(who.username, "officer", settings.officer_session_hours, version_of(stored)),
            "user": who.view(), "expires_in_hours": settings.officer_session_hours}


@router.get("/auth/officer/me")
def officer_me(who: Who = Depends(require_officer)):
    return who.view()


@router.get("/me/complaints")
def my_complaints(user: User = Depends(require_citizen), db: Session = Depends(get_db), lang: str = "en"):
    rows = db.scalars(select(Grievance).where(privacy.mine(user)).order_by(Grievance.created_at.desc())).all()
    cats = {c.category_id: c for c in db.scalars(select(Category))}
    out = []
    for g in rows:
        c = cats.get(g.category_id)
        out.append({"id": g.id, "status": g.status, "status_label": status_label(g.status, lang),
                    "category": c.subcategory if c else None, "created_at": iso(g.created_at), "due_at": iso(g.due_at),
                    "current_deadline": iso(escalation.current_deadline(g)), "privacy": privacy.mode_of(g),
                    "summary": (g.description or g.raw_text or "")[:140]})
    return out
