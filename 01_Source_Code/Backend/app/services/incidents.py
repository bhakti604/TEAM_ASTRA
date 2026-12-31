"""Acting on a whole incident (duplicate group) at once.

Safe lifecycle rules:
- an officer must have CONFIRMED the group first (the AI's grouping alone is not enough to act on many cases);
- each complaint is handled one by one through the normal action layer: its own status trail, audit row and message;
- a sensitive member is always skipped and must be handled individually;
- a member that is already resolved / closed, or belongs to another department, is skipped and reported, never forced;
- nobody's case is closed: each citizen still confirms or disputes for themselves.

The answer lists every member exactly once: done, skipped (a rule says no) or failed (a technical error). `pending` are the
members still open afterwards, and `notified` are the citizens who really got a message about this action.
"""
import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import CaseRelation, Category, Grievance, Incident, Notification
from app.services.access import Who, lead_scope
from app.services.actions import ActionError, Actor, PolicyBlocked, assign_department, set_status
from app.services.audit_chain import append_audit
from app.services.lifecycle import OPEN_STATUSES
from app.services.privacy import is_protected
from app.utils import iso, utcnow

log = logging.getLogger(__name__)


def refresh_status(db: Session, incident_id: str) -> None:
    """RESOLVED when no member is open any more; back to CONFIRMED / OPEN when one is reopened or joins."""
    inc = db.get(Incident, incident_id)
    if inc is None or inc.status == "SPLIT":
        return
    db.flush()
    open_ = db.scalar(select(func.count()).select_from(Grievance).where(Grievance.incident_id == incident_id,
                                                                        Grievance.status.in_(OPEN_STATUSES)))
    inc.status = "CONFIRMED" if open_ and inc.confirmed_by_officer else "OPEN" if open_ else "RESOLVED"
    inc.updated_at = utcnow()


def _last_message(db: Session, gid: str) -> int:
    return db.scalar(select(func.max(Notification.id)).where(Notification.grievance_id == gid, Notification.status == "SENT")) or 0


def _run(db: Session, who: Who, inc: Incident, what: str, fn, reached) -> dict:
    """`reached(g)` tells whether the action really took effect, also when something broke half-way."""
    if not inc.confirmed_by_officer:
        raise ActionError(409, "Confirm the group first: an officer must check that these complaints are the same problem")
    mine = set(db.scalars(select(Grievance.id).where(Grievance.incident_id == inc.id, *lead_scope(who))))
    done, skipped, failed, notified = [], [], [], []
    ids = list(db.scalars(select(Grievance.id).where(Grievance.incident_id == inc.id).order_by(Grievance.created_at)))
    for gid in ids:
        g = db.get(Grievance, gid)
        cat = db.get(Category, g.category_id) if g.category_id else None
        why = ("belongs to another department or taluka" if gid not in mine
               else "sensitive case: handle it individually" if is_protected(g, cat)
               else f"already {g.status.lower()}" if g.status not in OPEN_STATUSES else None)
        if why is None:
            seen = _last_message(db, gid)
            try:
                fn(g)
                db.flush()
            except (ActionError, PolicyBlocked) as e:
                why = getattr(e, "message", None) or str(e)
            except Exception as e:  # one broken case must not stop the others or be reported as done
                db.rollback()
                log.error("Group %s on %s: %s failed with %s", what, inc.id, gid, type(e).__name__)
                if not reached(db.get(Grievance, gid)):
                    failed.append({"id": gid, "reason": "technical error, nothing was changed. Try again or open the complaint"})
                    continue
            if why is None:
                done.append(gid)
                if _last_message(db, gid) > seen:
                    notified.append(gid)
                continue
        skipped.append({"id": gid, "reason": why})
    refresh_status(db, inc.id)
    open_now = set(db.scalars(select(Grievance.id).where(Grievance.incident_id == inc.id, Grievance.status.in_(OPEN_STATUSES))))
    pending = [i for i in ids if i in open_now]
    append_audit(db, actor="HUMAN_OFFICER", agent=who.username, tool=f"incident_{what}", record_id=inc.id,
                 summary=f"{who.username} {what} incident {inc.id}: {len(done)} done, {len(skipped)} skipped, {len(failed)} failed, "
                         f"{len(pending)} still open, {len(notified)} citizens told")
    return {"id": inc.id, "status": inc.status, "action": what, "done": done, "skipped": skipped, "failed": failed, "pending": pending, "notified": notified}


def _actor(who: Who, inc: Incident) -> Actor:
    return Actor(actor="HUMAN_OFFICER", officer_id=who.username, reason=f"Group action on {inc.id}")


def assign_all(db: Session, who: Who, inc: Incident, department_id: str) -> dict:
    return _run(db, who, inc, "assign", lambda g: assign_department(db, g, department_id, _actor(who, inc)),
                lambda g: g.assigned_dept == department_id)


def resolve_all(db: Session, who: Who, inc: Incident, resolution: str, checked: list[str] | None = None) -> dict:
    """With several things to do, somebody must say that each one is finished: "bin emptied" does not mean that the street is clean."""
    if len(inc.actions or []) > 1 and (left := [a for a in inc.actions if a not in (checked or [])]):
        raise ActionError(409, "This group has more than one thing to do. Not confirmed yet: " + "; ".join(left))
    return _run(db, who, inc, "resolve", lambda g: set_status(db, g, "RESOLVED", _actor(who, inc), note=resolution,
                                                              resolution_text=resolution),
                lambda g: g.status == "RESOLVED")


def _pair(db: Session, a: Grievance, b: Grievance) -> None:
    for g in (a, b):
        if is_protected(g, db.get(Category, g.category_id) if g.category_id else None):
            raise ActionError(409, f"{g.id} is a sensitive case and is never grouped")
    if a.id == b.id:
        raise ActionError(409, "Two different complaints are needed")


def _verdict(db: Session, a: Grievance, b: Grievance):
    from app.agents.duplicate import meaning_score
    from app.services import similarity

    x, y = a.embedding, b.embedding
    meaning = meaning_score(sum(p * q for p, q in zip(x, y))) if x is not None and y is not None and len(x) == len(y) else 0.0
    photos = similarity.photos_of(db, [a.id, b.id])
    return similarity.compare(similarity.facts(a, photos.get(a.id)), similarity.facts(b, photos.get(b.id)), meaning)


def _forget(db: Session, a: Grievance, b: Grievance) -> None:
    """The question is answered: it leaves both lists of suggestions."""
    for g, o in ((a, b), (b, a)):
        g.duplicate_suggestions = [s for s in g.duplicate_suggestions or [] if s["grievance_id"] != o.id] or None


def link(db: Session, who: Who, a: Grievance, b: Grievance, note: str = "") -> Incident:
    """An officer decides that two complaints are one incident."""
    from app.agents.duplicate import _next_incident_id, _recount, describe, relate

    _pair(db, a, b)
    if a.taluka != b.taluka:
        raise ActionError(409, "Only two complaints in the same taluka can be linked")
    v = _verdict(db, a, b)
    if a.category_id != b.category_id:
        ca, cb = (db.get(Category, x.category_id) if x.category_id else None for x in (a, b))
        if ca is None or cb is None or ca.category != cb.category or v.level == "LOW":  # "bin overflows" and "litter on the road" are two subcategories of one subject
            raise ActionError(409, "Only complaints about the same subject can be linked")
    if a.incident_id and b.incident_id:
        raise ActionError(409, "Both complaints are already in a group; split one out first")
    iid = a.incident_id or b.incident_id
    inc = db.get(Incident, iid) if iid else None
    if inc is None:
        inc = Incident(id=_next_incident_id(db), category_id=a.category_id, taluka=a.taluka, locality=a.locality or b.locality)
        db.add(inc)
        db.flush()
    a.incident_id = b.incident_id = inc.id
    inc.confirmed_by_officer, inc.status = True, "CONFIRMED"
    describe(db, inc, f"Grouped by an officer{f': {note}' if note else ''}. {v.sentence}")
    relate(db, a.id, b.id, "GROUPED", who.username, note)
    _forget(db, a, b)
    _recount(db, inc)
    refresh_status(db, inc.id)
    append_audit(db, actor="HUMAN_OFFICER", agent=who.username, tool="link_incident", record_id=inc.id,
                 summary=f"{who.username} linked {a.id} and {b.id} as the same problem{f': {note}' if note else ''}")
    return inc


def decide(db: Session, who: Who, a: Grievance, b: Grievance, decision: str, note: str) -> dict:
    """The officer's answer to a suggestion. Every answer is kept, and the system does not suggest the pair again."""
    from app.agents.duplicate import relate
    from app.services.notify import notify_officer_reply

    if decision == "GROUP":
        inc = link(db, who, a, b, note)
        return {"decision": decision, "incident_id": inc.id}
    _pair(db, a, b)
    if decision == "ASK":
        if len(note) < 5:
            raise ActionError(422, "Write what the citizen should tell you")
        notify_officer_reply(db, a, f"{a.id}: {note}", who.username)
        relate(db, a.id, b.id, "INFO_ASKED", who.username, note)
    else:
        if a.incident_id and a.incident_id == b.incident_id:
            raise ActionError(409, "They are in one group now; split one out first")
        relate(db, a.id, b.id, "SEPARATE" if decision == "SEPARATE" else "RELATED", who.username, note)
        _forget(db, a, b)
    append_audit(db, actor="HUMAN_OFFICER", agent=who.username, tool="decide_grouping", record_id=a.id, trace_id=a.trace_id,
                 summary=f"{who.username}: {a.id} and {b.id} -> {({'SEPARATE': 'kept separate', 'RELATED': 'related, but separate work', 'ASK': 'the citizen was asked for more information'})[decision]}{f' ({note})' if note else ''}")
    return {"decision": decision, "incident_id": None}


def relations(db: Session, gid: str) -> list[dict]:
    rows = db.scalars(select(CaseRelation).where((CaseRelation.a == gid) | (CaseRelation.b == gid)).order_by(CaseRelation.id))
    return [{"other_id": x.b if x.a == gid else x.a, "kind": x.kind, "note": x.note, "by": x.by, "at": iso(x.at)} for x in rows]


def evidence(db: Session, members: list[Grievance]) -> dict:
    """The citizens' pictures of one incident side by side: which complaint sent them, and how each pair compares."""
    from app.services import scene
    from app.services.evidence import look_at, same_picture
    from app.services.similarity import photos_of

    by_case = photos_of(db, [g.id for g in members])
    photos = [p for g in members for p in by_case.get(g.id, [])]
    pairs = []
    for i, p in enumerate(photos[:8]):
        for q in photos[i + 1:8]:
            x, y = look_at(p.id), look_at(q.id)
            if x is not None and y is not None and p.phash and q.phash:
                same = same_picture(x, y, p.phash, q.phash)
                pairs.append({"a": p.id, "b": q.id, "relation": "identical" if same == "copy" and p.phash == q.phash else "modified copy" if same else "different"})
    return {"image_understanding": scene.available(), "photos": [{"id": p.id, "grievance_id": p.grievance_id, "at": iso(p.created_at), "shows": (p.scene or {}).get("observations")} for p in photos], "pairs": pairs}
