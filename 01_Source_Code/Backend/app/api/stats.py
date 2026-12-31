from collections import Counter, defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.auth import require_district
from app.agents.classifier import _examples, classify
from app.db.models import AuditLog, Category, Grievance, HistoryCase, OfficerCorrection
from app.db.session import get_db
from app.services.llm import LLMError, ai_mode, get_llm

router = APIRouter(prefix="/api/stats", tags=["stats"], dependencies=[Depends(require_district)])


@router.get("/history")
def history_stats(db: Session = Depends(get_db)):
    """The numbers for the pitch, computed live from the history (not hard-coded)."""
    rows = list(db.scalars(select(HistoryCase)))
    resolved = [h for h in rows if h.days_taken is not None]
    breached = [h for h in resolved if h.breached_sla]
    by_cat: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for h in resolved:
        by_cat[h.category_id][1] += 1
        by_cat[h.category_id][0] += int(bool(h.breached_sla))
    names = {c.category_id: c.subcategory for c in db.scalars(select(Category))}
    worst = sorted(({"category_id": k, "subcategory": names.get(k), "breached": b, "resolved": n,
                     "breach_rate": round(b / n, 3)} for k, (b, n) in by_cat.items() if n >= 5),
                   key=lambda x: -x["breach_rate"])
    return {
        "total": len(rows),
        "resolved_with_date": len(resolved),
        "breached_sla": len(breached),
        "breach_rate": round(len(breached) / len(resolved), 3) if resolved else None,
        "worst_categories": worst[:8],
        "status": Counter(h.status for h in rows),
        "feedback": Counter(h.citizen_feedback for h in rows),
        "ai_auto_closed": sum(h.ai_auto_closed for h in rows),
        "sensitive_ai_auto_closed": sum(h.ai_auto_closed and h.sensitive for h in rows),
    }


@router.get("/live")
def live_stats(db: Session = Depends(get_db)):
    def counts(col):
        return {k or "NONE": v for k, v in db.execute(select(col, func.count()).group_by(col))}
    return {
        "grievances_by_status": counts(Grievance.status),
        "grievances_by_gate": counts(Grievance.gate_decision),
        "audit_rows": db.scalar(select(func.count()).select_from(AuditLog)),
        "blocked_actions": db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.outcome == "BLOCKED")),
    }


@router.get("/learning")
def learning(db: Session = Depends(get_db)):
    """How often officers had to correct the AI's category, overall and per ISO week."""
    corrected = dict(db.execute(select(OfficerCorrection.grievance_id, OfficerCorrection.old_category).order_by(OfficerCorrection.id.desc())).all())
    weeks: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    reviewed = agreed = 0
    # "Reviewed" = a person worked on the case (it was corrected, or an officer moved it past review).
    for g in db.scalars(select(Grievance).where(Grievance.gate_decision == "HUMAN_REVIEW", Grievance.channel.not_in(["simulator", "redteam"]))):
        ai = ((g.ai_details or {}).get("classification") or {}).get("category_id")
        if not ai or (g.id not in corrected and g.status in ("SUBMITTED", "IN_REVIEW")):
            continue
        ok = g.id not in corrected
        reviewed, agreed = reviewed + 1, agreed + ok
        y, w, _ = g.created_at.isocalendar()
        weeks[f"{y}-W{w:02d}"][0] += 1
        weeks[f"{y}-W{w:02d}"][1] += ok
    return {"reviewed": reviewed, "agreed": agreed, "corrections": len(corrected),
            "agreement_rate": round(agreed / reviewed, 3) if reviewed else None,
            "weeks": [{"week": k, "reviewed": n, "agreement_rate": round(a / n, 3)} for k, (n, a) in sorted(weeks.items())],
            "definition": "Of the cases an officer worked on, the share where the AI's category was kept. Drill and test cases are left out."}


@router.post("/learning/replay")
def learning_replay(limit: int = 20, db: Session = Depends(get_db)):
    """Does learning help? Each corrected complaint is classified again twice: without any corrections, and with all
    the OTHER corrections (its own is left out, so a pass means the AI generalised, not that it memorised)."""
    rows = db.execute(select(OfficerCorrection, Grievance).join(Grievance, Grievance.id == OfficerCorrection.grievance_id)
                      .order_by(OfficerCorrection.id.desc()).limit(max(1, min(limit, 50)))).all()
    before = after = tested = 0
    out = []
    for c, g in rows:
        kw = dict(description_en=g.description or g.raw_text, original=g.raw_text, category_guess=None, neighbours=[])
        same = set(db.scalars(select(OfficerCorrection.id).where(OfficerCorrection.grievance_id == g.id)))
        try:
            b = classify(get_llm(), db, **kw, examples="")[0]["category_id"]
            a = classify(get_llm(), db, **kw, examples=_examples(db, exclude=same))[0]["category_id"]
        except LLMError:
            continue
        tested, before, after = tested + 1, before + (b == c.new_category), after + (a == c.new_category)
        out.append({"grievance_id": g.id, "officer": c.new_category, "without_learning": b, "with_learning": a})
    return {"tested": tested, "correct_without_learning": before, "correct_with_learning": after, "ai": ai_mode(), "cases": out}
