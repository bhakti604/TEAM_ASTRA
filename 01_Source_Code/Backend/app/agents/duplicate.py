"""Duplicate Agent: group complaints about the same real-world incident.

Candidates: open grievances in the SAME taluka from the last 72 h, whatever their category: "the bin overflows" and "the road is full of
trash" can be one incident. services/similarity.py compares place, landmark, meaning, cause, category, asset, time and photos:

    HIGH    exact place, one cause, no contradiction, enough points -> one incident (an officer can confirm or split)
    MEDIUM  may belong together -> only suggested to the officer, who groups, keeps separate, marks as related or asks
    LOW     kept separate (another landmark, another village, "gate 2", another subject)

meaning rescales the raw cosine, because multilingual embeddings give even unrelated civic complaints a cosine around 0.75 (measured, see README
section 9): meaning = clip((cosine - floor) / (ceiling - floor), 0, 1).

Sensitive, confidential and anonymous complaints are never grouped automatically, and an ordinary complaint never even hears of them.
A new member must fit EVERY member of the group, so a chain of small steps cannot join two different places.
Every grievance keeps its own ID, photos, status trail and updates."""
from datetime import timedelta

import numpy as np
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import CaseRelation, Category, Grievance, Incident, Support
from app.db.session import begin_write
from app.services import similarity
from app.services.embeddings import get_embedder
from app.services.lifecycle import OPEN_STATUSES
from app.services.privacy import is_protected
from app.services.similarity import HIGH, LOW, MEDIUM
from app.utils import utcnow

MODEL = "incident-score-v2"


def meaning_score(cosine: float) -> float:
    e = get_embedder()  # each embedder has its own cosine scale; the settings values are calibrated for Gemini
    floor = getattr(e, "dup_floor", settings.dup_cosine_floor)
    ceiling = getattr(e, "dup_ceiling", settings.dup_cosine_ceiling)
    return float(np.clip((cosine - floor) / (ceiling - floor), 0.0, 1.0))


def decided(db: Session, gid: str) -> dict[str, str]:
    """other complaint -> what an officer already decided about the pair. The system never reverses that."""
    out = {}
    for x in db.scalars(select(CaseRelation).where(or_(CaseRelation.a == gid, CaseRelation.b == gid), CaseRelation.kind.in_(("SEPARATE", "RELATED"))).order_by(CaseRelation.id)):
        out[x.b if x.a == gid else x.a] = x.kind
    return out


def relate(db: Session, a: str, b: str, kind: str, by: str, note: str = "") -> CaseRelation:
    x = CaseRelation(a=min(a, b), b=max(a, b), kind=kind, by=by, note=note[:500])
    db.add(x)
    return x


def find_duplicates(db: Session, g: Grievance, vec: np.ndarray) -> list[dict]:
    if not g.category_id or not g.taluka:
        return []
    cat = {c.category_id: c for c in db.scalars(select(Category))}
    hidden = is_protected(g, cat.get(g.category_id))
    since = utcnow() - timedelta(hours=settings.dup_window_hours)
    q = select(Grievance).where(Grievance.id != g.id, Grievance.taluka == g.taluka, Grievance.created_at >= since,
                                Grievance.status.in_(OPEN_STATUSES), Grievance.embedding.is_not(None))
    if hidden:
        q = q.where(Grievance.category_id == g.category_id)
    others, known = [], decided(db, g.id)
    for c in db.scalars(q):
        # an officer of an ordinary case must not learn that a protected one exists
        if (is_protected(c, cat.get(c.category_id)) and not hidden) or known.get(c.id):
            continue
        others.append(c)
    photos = similarity.photos_of(db, [g.id, *(c.id for c in others)]) if not hidden else {}
    me, out = similarity.facts(g, photos.get(g.id)), []
    for c in others:
        other = np.asarray(c.embedding, dtype=np.float32)
        if other.shape != vec.shape:  # embedded by a different model (e.g. offline drill): not comparable
            continue
        cos = float(np.dot(vec, other))
        meaning = meaning_score(cos)
        f = similarity.facts(c, photos.get(c.id))
        v = similarity.compare(me, f, meaning, look_at_photos=False)
        if v.level != LOW and me.photos and f.photos:
            v = similarity.compare(me, f, meaning)
        if v.level == LOW and not (hidden and not v.against and meaning >= 0.8):
            continue
        out.append({"grievance_id": c.id, "incident_id": c.incident_id, "score": v.score, "cosine": round(cos, 4), "meaning": round(meaning, 3),
                    "same_locality": bool(g.locality and c.locality and g.locality.lower() == c.locality.lower()), "level": v.level if not hidden else MEDIUM, "relation": v.relation if not hidden else "possible",
                    "factors": v.factors, "reasons": v.reasons if not hidden else [], "against": v.against, "unknown": v.unknown, "explanation": v.sentence if not hidden else "Both are about the same protected subject. They are never grouped automatically.",
                    "photos": v.photos, "linkable": v.level == HIGH and not hidden, "hours_apart": round(v.minutes / 60, 1)})
    return sorted(out, key=lambda x: (x["level"] != HIGH, -x["score"]))


def _next_incident_id(db: Session) -> str:
    begin_write(db)
    last = db.scalar(select(Incident.id).order_by(Incident.id.desc()).limit(1))
    return f"INC-{(int(last.split('-')[1]) + 1) if last else 1:04d}"


def _recount(db: Session, inc: Incident) -> None:
    db.flush()
    inc.member_count = db.scalar(select(func.count()).select_from(Grievance).where(Grievance.incident_id == inc.id))
    inc.updated_at = utcnow()


def members_of(db: Session, incident_id: str) -> list[Grievance]:
    return list(db.scalars(select(Grievance).where(Grievance.incident_id == incident_id).order_by(Grievance.created_at)))


def describe(db: Session, inc: Incident, explanation: str | None = None) -> None:
    """The group's own sentence, cause and work, from every member. Work that an officer added stays."""
    db.flush()
    members = [g for g in members_of(db, inc.id) if not is_protected(g, db.get(Category, g.category_id) if g.category_id else None)]
    if not members:
        return
    added = [similarity.read(x.grievance_id, x.text, taluka=inc.taluka, locality=inc.locality) for x in db.scalars(select(Support).where(Support.grievance_id.in_([g.id for g in members])))]
    c = similarity.common([similarity.facts(g) for g in members] + added)
    inc.description, inc.root_cause = c["description"], c["root_cause"]
    inc.actions = list(dict.fromkeys([*c["actions"], *(x for x in inc.actions or [] if x not in similarity.issues.ACTION.values() and x != similarity.issues.CHECK_CLEAN)]))
    if explanation:
        inc.explanation = explanation


def _fits_all(db: Session, g: Grievance, vec: np.ndarray, incident_id: str) -> bool:
    me = similarity.facts(g)
    return all(not similarity.compare(me, similarity.facts(m), 0.8, look_at_photos=False).against for m in members_of(db, incident_id) if m.id != g.id) \
        and not (set(decided(db, g.id)) & {m.id for m in members_of(db, incident_id)})


def link_or_suggest(db: Session, g: Grievance, cat: Category, candidates: list[dict], automatic: bool = True) -> dict:
    """automatic=False: the citizen said that it is another problem than the one already reported, so an officer decides."""
    vec = np.asarray(g.embedding, dtype=np.float32) if g.embedding is not None else np.zeros(1)
    protected = is_protected(g, cat)
    likely = [c for c in candidates if c["linkable"] and automatic and settings.group_automatic and not protected and (not c["incident_id"] or _fits_all(db, g, vec, c["incident_id"]))]
    suggest = [c for c in candidates if c not in likely]
    g.duplicate_suggestions = suggest[:5] or None
    past = None
    if not protected and g.taluka and (found := similarity.repaired_before(db, similarity.facts(g))):
        old, v = found
        past = {"grievance_id": old.id, "incident_id": old.incident_id, "resolved_at": old.resolved_at.isoformat(),
                "explanation": f"A new incident with a history: {similarity._and([x for x in v.reasons if not x.startswith('they were')])}, and the earlier complaint {old.id} was finished on {old.resolved_at:%d %b %Y}."}
        if not db.scalar(select(CaseRelation.id).where(CaseRelation.a == min(old.id, g.id), CaseRelation.b == max(old.id, g.id), CaseRelation.kind == "RECURS")):
            relate(db, old.id, g.id, "RECURS", "SYSTEM", past["explanation"])
    extra = {"recurs_from": past} if past else {}
    if not likely:
        return {"action": "suggested" if suggest else "none", "incident_id": None, "best": (suggest or [None])[0], **extra}

    best = likely[0]
    # Two reports of one problem can be processed at the same moment: look again once nobody else can write.
    begin_write(db)
    other = db.get(Grievance, best["grievance_id"])
    db.refresh(other, ["incident_id"])
    if other.incident_id is None:  # another match may have got a group in the meantime: join it instead of opening a second one
        for c in likely[1:]:
            x = db.get(Grievance, c["grievance_id"])
            db.refresh(x, ["incident_id"])
            if x.incident_id and _fits_all(db, g, vec, x.incident_id):
                best, other = c, x
                break
    if joined := db.scalar(select(Grievance.incident_id).where(Grievance.id == g.id)):
        inc = db.get(Incident, joined)  # the other report has just put this one into a group
        g.incident_id = joined
        _recount(db, inc)
        return {"action": "linked", "incident_id": inc.id, "created_incident": False, "best": best, "member_count": inc.member_count, **extra}
    if other.incident_id:
        inc = db.get(Incident, other.incident_id)
        created = False
    else:
        inc = Incident(id=_next_incident_id(db), category_id=other.category_id, taluka=g.taluka, locality=g.locality or other.locality)
        db.add(inc)
        db.flush()
        other.incident_id = inc.id
        created = True
    g.incident_id = inc.id
    for c in likely:  # reports that arrived at the same moment and found nothing yet
        late = db.get(Grievance, c["grievance_id"])
        db.refresh(late, ["incident_id"])
        if late.incident_id is None and late.status in OPEN_STATUSES and _fits_all(db, late, vec, inc.id):
            late.incident_id = inc.id
            db.flush()
    inc.recurs_from = inc.recurs_from or (past or {}).get("grievance_id")
    describe(db, inc, best["explanation"])
    _recount(db, inc)
    return {"action": "linked", "incident_id": inc.id, "created_incident": created, "best": best, "member_count": inc.member_count, **extra}


def look_again(db: Session, g: Grievance) -> dict | None:
    """After the citizen added a photo: it can support a group or a suggestion. A complaint that is already grouped, protected or finished stays as it is."""
    cat = db.get(Category, g.category_id) if g.category_id else None
    if cat is None or g.embedding is None or g.incident_id or g.status not in OPEN_STATUSES or is_protected(g, cat):
        return None
    res = link_or_suggest(db, g, cat, find_duplicates(db, g, np.asarray(g.embedding, dtype=np.float32)))
    return res if res["action"] != "none" else None
