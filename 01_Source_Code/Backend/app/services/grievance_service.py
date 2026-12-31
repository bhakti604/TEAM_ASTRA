"""Creating a grievance record. Shared by POST /api/grievances (manual / tests) and the
intake flow (POST /api/intake/submit), so both mask PII, set the SLA and log the same way."""
import threading
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.policy_gate import GATE_VERSION, policy_gate
from app.api.schemas import GrievanceCreate
from app.db.models import AnonymousAccess, Category, Department, Grievance, ProtectedIdentity, StatusHistory
from app.db.session import begin_write
from app.services import area, place, policy, privacy, vault
from app.services.audit_chain import append_audit
from app.services.geo import coords_for, normalize_locality, normalize_taluka
from app.services.jurisdiction import jurisdiction_problem
from app.services.lifecycle import change_status
from app.services.pii import citizen_ref, mask_pii
from app.services.priority import compute_priority
from app.services.safety_terms import legal_matches
from app.utils import utcnow

_id_lock = threading.Lock()


@dataclass(frozen=True)
class Private:
    """How to protect the person who files. `filer` is a User, or somebody with a private code (then only the code's hash is linked)."""
    mode: str
    filer: object
    words: list[str]
    contact: str | None = None


class UnknownCategory(ValueError):
    pass


def next_grievance_id(db: Session) -> str:
    prefix = f"GRV-{utcnow().year}-"
    last = db.scalar(select(Grievance.id).where(Grievance.id.like(f"{prefix}%")).order_by(Grievance.id.desc()).limit(1))
    n = int(last.rsplit("-", 1)[1]) + 1 if last else 1
    return f"{prefix}{n:05d}"


def apply_category(db: Session, g: Grievance, cat: Category, *, affected: str = "individual",
                   vulnerable_groups: list[str] | None = None, report_count: int = 1) -> None:
    """Set the due date, responsible department and open questions from the active policy, and the priority."""
    policy.stamp(db, g)
    pr = compute_priority(default_priority=cat.default_priority, urgency=g.urgency, affected=affected,
                          text=f"{g.raw_text} {g.description or ''}", vulnerable_groups=vulnerable_groups,
                          report_count=report_count)
    g.priority_score, g.priority_breakdown = pr.score, pr.breakdown


def _protect(db: Session, g: Grievance, p: Private) -> None:
    """In the same transaction as the case, so it never exists with an open identity."""
    g.privacy_mode = p.mode
    if p.mode == privacy.ANONYMOUS:
        db.flush()
        db.get(AnonymousAccess, p.filer.verifier).grievance_id = g.id
        privacy.hide_home(g)
        if p.words:
            db.add(ProtectedIdentity(grievance_id=g.id, sealed=vault.seal({"words": p.words})))
        return
    g.contact = p.contact
    privacy.seal_case(db, g, p.filer, p.words)


def create_grievance_record(db: Session, body: GrievanceCreate, *, run_gate: bool = True, user_id: int | None = None,
                            submission_key: str | None = None, private: Private | None = None, spot: place.Spot | None = None) -> Grievance:
    """Every way a complaint can be registered ends here, so the district is checked here once more. Raises area.OutsideArea before anything is written."""
    if elsewhere := area.problem_with(taluka=body.taluka, locality=body.locality, text=None if submission_key else body.raw_text):
        raise area.OutsideArea(elsewhere)
    cat = None
    if body.category_id:
        cat = db.get(Category, body.category_id)
        if not cat:
            raise UnknownCategory(body.category_id)

    text, pii_found = mask_pii(body.raw_text)
    description = mask_pii(body.description)[0] if body.description else None
    taluka = normalize_taluka(body.taluka)
    locality = normalize_locality(body.locality)
    if body.lat is not None and body.lng is not None:
        lat, lng = body.lat, body.lng
    else:
        lat, lng = coords_for(taluka) or (None, None)
    trace_id = body.trace_id or uuid.uuid4().hex

    begin_write(db)
    with _id_lock:
        now = utcnow()  # taken together with the number, so both always have the same order
        gid = next_grievance_id(db)
        g = Grievance(
            id=gid, citizen_ref=citizen_ref(body.contact), contact=body.contact, channel=body.channel,
            language=body.language, raw_text=text, description=description, category_id=body.category_id,
            confidence=body.confidence, taluka=taluka, locality=locality, lat=lat, lng=lng,
            urgency=body.urgency, audio_url=body.audio_url, image_before=body.image_before,
            status="SUBMITTED", trace_id=trace_id, created_at=now, updated_at=now,
            user_id=user_id, submission_key=submission_key,  # saved together with the case: a retry always finds it
        )
        if cat:
            apply_category(db, g, cat, affected=body.affected)
        db.add(g)
        if private:
            _protect(db, g, private)
        place.attach(db, g, spot, private.mode if private else privacy.NORMAL)
        db.add(StatusHistory(grievance_id=gid, old_status=None, new_status="SUBMITTED", actor="CITIZEN",
                             note=f"Filed via {body.channel}", timestamp=now))
        append_audit(db, actor="CITIZEN", tool="create_grievance", record_id=gid, trace_id=trace_id,
                     summary=f"Grievance filed via {body.channel} (lang={body.language}); "
                             f"PII masked: {', '.join(pii_found) if pii_found else 'none'}")

    if cat and run_gate:
        eff = policy.effective_for(db, g)
        dept = db.get(Department, eff.department_id)
        d = policy_gate(cat, body.confidence, legal_claim=", ".join(legal_matches(f"{text} {description or ''}")) or None,
                        out_of_jurisdiction=jurisdiction_problem(dept, taluka),
                        local_review=f"{cat.category_id} in {taluka}" if eff.local_review else None)
        g.gate_decision, g.gate_rule, g.gate_reason = d.decision, d.rule, d.reason
        if not d.is_auto:
            change_status(db, g, "IN_REVIEW", "AI_SYSTEM", note=f"Policy gate: {d.reason}")
        append_audit(db, actor="AI_SYSTEM", agent="PolicyGate", model=GATE_VERSION,
                     confidence=body.confidence if body.confidence is not None else 0.0,
                     tool="policy_gate", record_id=gid, policy_rule=f"{d.rule}: {d.reason}",
                     summary=f"Gate decision {d.decision}", trace_id=trace_id)
    return g
