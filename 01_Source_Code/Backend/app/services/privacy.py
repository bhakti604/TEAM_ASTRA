"""Who may learn what about the person behind a complaint.

A grievance is PROTECTED when its category is sensitive / identity-hiding, when the complaint itself showed a sensitive
signal although it was filed under an ordinary category, or when the citizen chose a private mode. Protected means:
neutral messages, never auto-grouped, never in a public notice, map or example.

Modes (Grievance.privacy_mode):
  NORMAL        the case row knows the account; officers see a masked reference
  CONFIDENTIAL  the case row does not know the account; it is encrypted in protected_identities, and can be opened
                only by officers with that permission, for a case they lead, with a written reason (api/privacy.py)
  ANONYMOUS     nobody knows: no account, phone number or stable reference is stored; the citizen holds a private code
"""
import re
from contextlib import ExitStack, contextmanager

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AnonymousAccess, Category, Grievance, IdentityAccess, ProtectedIdentity, User
from app.services import vault
from app.services.pii import citizen_ref, mask_buildings
from app.services.safety_terms import PERSONAL_TOPICS, sensitive_matches

NORMAL, CONFIDENTIAL, ANONYMOUS = "NORMAL", "CONFIDENTIAL", "ANONYMOUS"

# Who handles a personal topic when the category itself does not already say so. Never the department that is accused:
# complaints about officials go to the coordination cell. "threat" is left out: it also matches stray dogs or a wall
# that may fall, so a person decides.
SPECIALISTS = [
    ("child_safety", "D018"), ("harassment", "D017"), ("domestic_violence", "D017"), ("workplace_harassment", "D017"),
    ("confidential_medical", "D004"), ("corruption", "D020"), ("whistleblowing", "D020"), ("discrimination", "D020"), ("intimidation", "D016"),
]


def mode_of(g: Grievance) -> str:
    return g.privacy_mode or NORMAL


def is_private(g: Grievance) -> bool:
    return g.privacy_mode in (CONFIDENTIAL, ANONYMOUS)


def hides_place(g: Grievance, cat: Category | None) -> bool:
    """A pothole reported confidentially still needs its address; harassment does not get one on a dashboard."""
    return bool(cat and (cat.sensitive or cat.identity_hiding)) or bool(g.sensitive_signal)


def is_protected(g: Grievance, cat: Category | None) -> bool:
    return hides_place(g, cat) or is_private(g)


def personal(topics) -> list[str]:
    return sorted(set(topics or ()) & PERSONAL_TOPICS)


def topics_of(g: Grievance) -> list[str]:
    """The personal topics of a case (for older rows: read again from the words)."""
    return personal(g.privacy_topics if g.privacy_topics is not None else sensitive_matches(f"{g.raw_text} {g.description or ''}"))


def specialist(topics: list[str]) -> str | None:
    return next((dept for topic, dept in SPECIALISTS if topic in topics), None)


def text_for_officers(g: Grievance, cat: Category | None, text: str | None) -> str | None:
    """The exact place is hidden in its own field, so it must not stand in the words either. The name of a building can tell who
    lives there, so officers never see it in a protected case."""
    if is_protected(g, cat):
        text = mask_buildings(text)
    if text and g.locality and hides_place(g, cat):
        return re.sub(re.escape(g.locality), "[PLACE]", text, flags=re.IGNORECASE)
    return text


@contextmanager
def inside(private: bool = True):
    """The words of a private or personal case never leave this server: Gemini is replaced by the offline rules."""
    from app.services import offline_ai as o
    from app.services.embeddings import GeminiEmbedder, get_embedder, use_embedder
    from app.services.llm import GeminiLLM, get_llm, use_llm

    with ExitStack() as stack:
        if private and isinstance(get_llm(), GeminiLLM):
            stack.enter_context(use_llm(o.OfflineRulesLLM()))
        if private and isinstance(get_embedder(), GeminiEmbedder):
            stack.enter_context(use_embedder(o.OfflineEmbedder()))
        yield


def stays_inside(g: Grievance) -> bool:
    return is_private(g) or bool(topics_of(g))


def hide_home(g: Grievance) -> bool:
    """Take the names of buildings out of the stored case. True when something was hidden; the caller keeps the original encrypted."""
    before = (g.raw_text, g.description, g.locality)
    g.raw_text, g.description, g.locality = (mask_buildings(t) for t in before)
    if g.locality and "[BUILDING]" in g.locality:
        g.locality = g.locality.replace("[BUILDING]", "").strip(" ,") or None
    return before != (g.raw_text, g.description, g.locality)


# ---------- confidential: the identity lives in its own encrypted record ----------
def seal_case(db: Session, g: Grievance, user: User | None, originals: list[str] | None = None) -> None:
    """Take the account off the case. The citizen still finds it (owner_key); the case row alone names nobody."""
    if db.get(ProtectedIdentity, g.id):
        return
    if user is None and g.user_id:
        user = db.get(User, g.user_id)
    words = originals or []
    stored = g.raw_text
    if hide_home(g) and not words:
        words = [stored]
    data = {"name": user.name if user else None, "phone": user.phone if user else None, "contact": g.contact, "words": words}
    db.add(ProtectedIdentity(grievance_id=g.id, owner_key=vault.owner_key(user.id) if user else None, sealed=vault.seal(data)))
    from app.services.place import soften  # local import: place reads this module

    soften(db, g.id)
    g.visual = None
    g.user_id, g.contact, g.citizen_ref = None, None, citizen_ref(None)
    g.privacy_mode = g.privacy_mode or CONFIDENTIAL


def owns(db: Session, user: User, g: Grievance) -> bool:
    if g.user_id is not None:
        return g.user_id == user.id
    p = db.get(ProtectedIdentity, g.id)
    return p is not None and p.owner_key is not None and p.owner_key == vault.owner_key(user.id)


def mine(user: User):
    """WHERE clause: the complaints of this account, confidential ones included."""
    return (Grievance.user_id == user.id) | Grievance.id.in_(select(ProtectedIdentity.grievance_id).where(ProtectedIdentity.owner_key == vault.owner_key(user.id)))


def viewings(db: Session, gid: str) -> list[IdentityAccess]:
    return list(db.scalars(select(IdentityAccess).where(IdentityAccess.grievance_id == gid).order_by(IdentityAccess.id)))


def anonymous_case(db: Session, verifier: str) -> str | None:
    a = db.get(AnonymousAccess, verifier)
    return a.grievance_id if a else None
