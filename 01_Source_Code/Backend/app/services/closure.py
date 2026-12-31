"""May this case be marked RESOLVED? One rule for officers, departments and the AI, checked inside the action layer.
Resolving never closes a case: only the citizen's confirmation does."""
from sqlalchemy.orm import Session

from app.db.models import Grievance
from app.services import policy


def blocker(db: Session, g: Grievance, note: str | None) -> str | None:
    from app.services.tasks import open_mandatory, unchecked_safety

    if tasks := open_mandatory(db, g.id):
        return f"{g.id} stays open until every mandatory task is done. Open: " + ", ".join(f"{t.id} {t.title} ({t.department_id})" for t in tasks)
    if left := unchecked_safety(db, g.id):
        return f"{g.id} stays open until a supervisor has checked the safety work: " + ", ".join(f"{t.id} {t.title} ({t.department_id})" for t in left)
    eff = policy.effective_for(db, g)
    mode = eff.evidence_mode if eff else None
    if mode == "before_after":
        ev = g.evidence or {}
        if not ev.get("after"):
            return f"Policy {g.policy_version} needs a before and an after photo for this category. Add them, then accept the evidence"
        if ev.get("decision") != "ACCEPTED":
            return "An officer must look at the before and after photos and accept them first. The automatic check alone never confirms a repair"
    if mode == "officer_note" and len((note or "").strip()) < 5:
        return f"Policy {g.policy_version} needs a work note: write what was done"
    return None
