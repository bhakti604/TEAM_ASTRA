"""The active policy, and changing it while the system runs.

- `active(db)` is read on every decision, so a new version applies at once: no restart, no code change.
- `activate()` validates everything first, then writes the new version, the category / department tables and every
  re-evaluated open case in ONE transaction. An error leaves the previous version active and untouched.
- Work that leaves the database (webhooks, messages) is done afterwards from the case_events outbox: a crash in between
  is caught up by the next run, and activating the same version again does nothing.
- A case keeps its number, its submission date and its history. The due date is counted from the ORIGINAL submission.
"""
import threading
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.policy_gate import policy_gate
from app.config import settings
from app.db.models import CaseEvent, Category, Department, Grievance, HistoryCase, PolicyVersion, WorkOrder
from app.services.audit_chain import append_audit
from app.services.lifecycle import OPEN_STATUSES, change_status
from app.services.policy_pack import (DEFAULT_ESCALATION, FILES, Cat, Effective, Pack, PolicyError, build, checksum, parse_files, read_folder,
                                      talukas_of, version_number)
from app.utils import iso, utcnow

SUPPLIED = settings.data_dir / "policy_updates"
OPEN_WO = ("CREATED", "SENT", "SEND_FAILED", "ACCEPTED")
_lock = threading.Lock()
_effects_lock = threading.Lock()
_cache: tuple[int, Pack] | None = None


class PolicyConflict(Exception):
    """The files are fine, but this version cannot be activated now (order, or the same name with other content)."""


# ---------- reading ----------
def _v1(db: Session) -> Pack:
    """Before the first update: the three original CSVs, as loaded into the tables."""
    cats = {c.category_id: Cat(c.category_id, c.responsible_department_id, c.sla_days, c.sensitive, c.identity_hiding, c.auto_resolution_allowed,
                               c.default_priority, (), None, DEFAULT_ESCALATION) for c in db.scalars(select(Category))}
    return Pack("V1", cats, {d.department_id: d.department_name for d in db.scalars(select(Department))})


def active_row(db: Session) -> PolicyVersion | None:
    return db.scalar(select(PolicyVersion).where(PolicyVersion.status == "ACTIVE").order_by(PolicyVersion.id.desc()).limit(1))


def active(db: Session) -> Pack:
    global _cache
    pid = db.scalar(select(PolicyVersion.id).where(PolicyVersion.status == "ACTIVE").order_by(PolicyVersion.id.desc()).limit(1))
    if pid is None:
        return _v1(db)
    cached = _cache
    if cached is None or cached[0] != pid:
        row = db.get(PolicyVersion, pid)
        cached = _cache = (pid, build(row.version, row.snapshot))
    return cached[1]


def effective_for(db: Session, g: Grievance) -> Effective | None:
    return active(db).effective(g.category_id, g.taluka)


# ---------- one case under the active policy ----------
def stamp(db: Session, g: Grievance) -> Effective | None:
    """Write what the active policy says onto the case: version, department, due date, missing answers."""
    pack = active(db)
    e = pack.effective(g.category_id, g.taluka)
    g.policy_version = pack.version
    g.policy_dept = e.department_id if e else None
    g.pending_fields = pack.field_problems(g.category_id, g.answers) or None
    if e:
        g.due_at = e.due(g.created_at or utcnow())
    return e


def add_event(db: Session, g: Grievance, kind: str, key: str, message: str, data: dict | None = None, *, at: datetime | None = None,
              effects: bool = False) -> CaseEvent | None:
    """Record something once. Returns None when this key was already processed."""
    db.flush()
    if db.scalar(select(CaseEvent.id).where(CaseEvent.key == key)) is not None:
        return None
    ev = CaseEvent(grievance_id=g.id, kind=kind, key=key, message=message, data=data or {}, at=at or utcnow(), effects_done=not effects)
    db.add(ev)
    db.flush()
    return ev


def reevaluate(db: Session, g: Grievance, old: Pack, new: Pack) -> CaseEvent | None:
    """Apply `new` to one open case. Database changes only; no commit, nothing sent."""
    before = old.effective(g.category_id, g.taluka)
    after = new.effective(g.category_id, g.taluka)
    old_due, old_dept, old_pending = g.due_at, g.assigned_dept, {p["field_id"] for p in g.pending_fields or []}
    given = g.policy_dept or (before.department_id if before else None)  # what the previous policy gave this case
    g.policy_version = new.version
    if after is None:  # not classified yet: the officer who classifies it uses the new rules
        g.policy_dept = None
        return add_event(db, g, "POLICY", f"policy:{new.version}:{g.id}", f"Policy {new.version} is active; this case has no category yet")
    g.policy_dept, g.due_at = after.department_id, after.due(g.created_at)
    g.pending_fields = new.field_problems(g.category_id, g.answers) or None

    # Move the case only when it sits where the old policy put it. An officer's own choice of department stays.
    was_default = given is not None and g.assigned_dept == given
    moved = bool(g.assigned_dept and was_default and g.assigned_dept != after.department_id)
    if moved:
        g.assigned_dept, g.assigned_officer = after.department_id, None
        if (g.escalation_level or 0) < 2:  # the senior officer stays responsible
            g.assignee = f"{new.departments[after.department_id]} - {'Supervisor' if g.escalation_level else 'Duty Officer'} (Demo)"

    review = g.gate_decision == "AUTO_ROUTE" and after.review_required
    if review:
        cat = new.categories[g.category_id]
        d = policy_gate(cat, g.confidence, local_review=f"{g.category_id} in {g.taluka}" if after.local_review else None)
        g.gate_decision, g.gate_rule, g.gate_reason = "HUMAN_REVIEW", d.rule, f"Policy {new.version}: {d.reason}"
        if g.status in ("ASSIGNED", "IN_PROGRESS"):
            change_status(db, g, "IN_REVIEW", "SYSTEM", note=g.gate_reason)

    asked = [p["field_id"] for p in g.pending_fields or [] if p["field_id"] not in old_pending]
    parts = []
    if moved:
        parts.append(f"department {old_dept} -> {after.department_id}")
    elif given and given != after.department_id:
        parts.append(f"responsible department {given} -> {after.department_id}"
                     + (" (kept with the officer's choice)" if g.assigned_dept else ""))
    if old_due != g.due_at:
        parts.append(f"deadline {old_due.date() if old_due else '-'} -> {g.due_at.date()} (counted from the original submission)")
    if review:
        parts.append("now needs human review")
    if asked:
        parts.append(f"new question(s): {', '.join(asked)}")
    data = {"from_version": old.version, "to_version": new.version, "old_department": old_dept or given,
            "new_department": g.assigned_dept or after.department_id, "moved": moved, "old_due_at": iso(old_due), "new_due_at": iso(g.due_at),
            "review_added": review, "asked": asked, "overdue": g.due_at < utcnow()}
    return add_event(db, g, "POLICY", f"policy:{new.version}:{g.id}", f"Policy {old.version} -> {new.version}: " + ("; ".join(parts) or "no change for this case"),
                     data, effects=bool(parts))


# ---------- activation ----------
def _must_keep(db: Session) -> dict[str, set[str]]:
    cats = set(db.scalars(select(HistoryCase.category_id).distinct())) | set(db.scalars(select(Grievance.category_id).distinct()))
    depts = set(db.scalars(select(HistoryCase.department_id).distinct())) | set(db.scalars(select(Grievance.assigned_dept).distinct()))
    return {"categories": cats - {None}, "departments": depts - {None}}


def _write_tables(db: Session, raw: dict[str, list[dict]]) -> None:
    for d in raw["departments"]:
        db.merge(Department(department_id=d["department_id"], department_name=d["department_name"], service_scope=d["service_scope"],
                            jurisdiction_type=d["jurisdiction_type"], jurisdiction_talukas=talukas_of(d["jurisdiction_mapping"]),
                            contact_email_demo=d["contact_email_demo"], contact_channel=d["contact_channel"], mock_webhook_id=d["mock_webhook_id"],
                            is_real_contact=d["is_real_contact"] == "True", notes=d["notes"]))
    db.flush()
    for c in raw["categories"]:
        db.merge(Category(category_id=c["category_id"], category=c["category"], subcategory=c["subcategory"],
                          responsible_department_id=c["responsible_department_id"], responsible_department=c["responsible_department"],
                          default_assignee=c["default_assignee"], sla_days=int(c["sla_days"]), sensitive=c["sensitive"] == "True",
                          identity_hiding=c["identity_hiding"] == "True", default_priority=c["default_priority"],
                          auto_resolution_allowed=c["auto_resolution_allowed"] == "True", policy_note=c["policy_note"]))
    db.flush()


def check(db: Session, version: str, files: dict[str, bytes]) -> tuple[Pack, dict, str]:
    """Validate without changing anything."""
    raw = parse_files(files)
    return build(version, raw, must_keep=_must_keep(db)), raw, checksum(raw)


def activate(db: Session, version: str, files: dict[str, bytes], actor: str) -> dict:
    """All or nothing. Returns {"result": "activated" | "already_active", ...}; raises PolicyError / PolicyConflict."""
    with _lock:
        try:
            pack, raw, digest = check(db, version, files)
        except PolicyError as e:
            db.rollback()
            db.add(PolicyVersion(version=(version or "?")[:12], status="REJECTED", checksum="", errors=e.errors[:50], actor=actor))
            append_audit(db, actor="HUMAN_OFFICER", agent=actor, tool="activate_policy", outcome="BLOCKED", policy_rule="POLICY_VALIDATION",
                         summary=f"Policy {version[:12]} refused, {active(db).version} stays active: {e.errors[0]['message']}"
                                 + (f" (+{len(e.errors) - 1} more)" if len(e.errors) > 1 else ""))
            raise
        old_row, old = active_row(db), active(db)
        have, want = version_number(old.version), version_number(version)
        if want == have:
            if old_row and old_row.checksum == digest:
                run_effects(db)  # finish anything an interrupted activation left behind
                return {"result": "already_active", "version": version, "message": f"{version} is already active. Nothing was changed.", **(old_row.report or {})}
            raise PolicyConflict(f"{version} is already active with different content. Give changed rules a new version number.")
        if want < have:
            raise PolicyConflict(f"{old.version} is active; going back to {version} is not allowed.")
        if want != have + 1:
            raise PolicyConflict(f"Updates are applied in order: activate V{have + 1} before {version}.")
        try:
            if old_row is None:  # keep the original rules in the log as V1
                db.add(PolicyVersion(version="V1", status="SUPERSEDED", checksum="original-csvs", actor="SYSTEM",
                                     report={"categories": len(old.categories), "departments": len(old.departments), "local_rules": 0, "fields": 0}))
            else:
                old_row.status = "SUPERSEDED"
            _write_tables(db, raw)
            events = [ev for g in db.scalars(select(Grievance).where(Grievance.status.in_(OPEN_STATUSES)).order_by(Grievance.id))
                      if (ev := reevaluate(db, g, old, pack))]
            report = {"categories": len(pack.categories), "departments": len(pack.departments), "local_rules": len(pack.rules), "fields": len(pack.fields),
                      "open_cases_checked": len(events), "cases_moved": sum(bool(e.data.get("moved")) for e in events),
                      "deadlines_changed": sum(e.data.get("old_due_at") != e.data.get("new_due_at") for e in events),
                      "review_added": sum(bool(e.data.get("review_added")) for e in events),
                      "cases_with_new_questions": sum(bool(e.data.get("asked")) for e in events)}
            db.add(PolicyVersion(version=version, status="ACTIVE", checksum=digest, snapshot=raw, report=report, actor=actor))
            # append_audit commits, so the version, the tables, every case and this row become visible together
            append_audit(db, actor="HUMAN_OFFICER", agent=actor, tool="activate_policy", policy_rule=f"POLICY_{version}",
                         summary=f"Policy {old.version} -> {version} activated: {report}")
        except Exception:
            db.rollback()
            raise
    run_effects(db)
    return {"result": "activated", "version": version, "message": f"{version} is now active.", **report}


# ---------- effects, after the commit ----------
def _transfer_work_order(db: Session, g: Grievance, ev: CaseEvent) -> str | None:
    """The case has ONE work order. On a policy change the same order is updated or handed to the new department."""
    from app.services.webhooks import deliver

    wo = db.scalar(select(WorkOrder).where(WorkOrder.grievance_id == g.id, WorkOrder.status.in_(OPEN_WO)).order_by(WorkOrder.id.desc()).limit(1))
    if wo is None:
        return None
    from app.services.privacy import is_protected

    masked = is_protected(g, db.get(Category, g.category_id))
    payload = {**(wo.payload or {}), "due_at": iso(g.due_at), "policy_version": g.policy_version}
    if masked:
        payload |= {"locality": None, "details": "Protected case: details are available to the assigned officer in the console."}
    old_dept, moved = wo.department_id, wo.department_id != g.assigned_dept and bool(ev.data.get("moved"))
    if moved:
        new_dept, prev = db.get(Department, g.assigned_dept), db.get(Department, old_dept)
        payload |= {"event": "WORK_ORDER", "transferred_from": old_dept, "callback": f"/mock-webhooks/{new_dept.mock_webhook_id}/complete"}
        wo.department_id, wo.webhook_id = new_dept.department_id, new_dept.mock_webhook_id
        wo.payload = payload
        deliver(db, prev.mock_webhook_id, {"event": "WORK_ORDER_WITHDRAWN", "work_order_id": wo.id, "grievance_id": g.id,
                                           "message": f"Handed to {new_dept.department_id} by policy {g.policy_version}"})
        wo.response = deliver(db, new_dept.mock_webhook_id, payload)
        wo.status = "SENT" if wo.response["received"] else "SEND_FAILED"
        return f"{wo.id} handed over from {old_dept} to {wo.department_id}"
    wo.payload = payload
    deliver(db, wo.webhook_id, {**payload, "event": "WORK_ORDER_UPDATED"})
    return f"{wo.id} updated"


def run_effects(db: Session) -> int:
    """Send what each policy change still owes: webhook, message, audit row. Also catches a complaint that was filed
    while a version was being activated."""
    from app.services.notify import notify_citizen

    done = 0
    with _effects_lock:
        pack = active(db)
        if pack.version != "V1":
            for g in db.scalars(select(Grievance).where(Grievance.status.in_(OPEN_STATUSES), Grievance.gate_decision.is_not(None),
                                                        (Grievance.policy_version != pack.version) | Grievance.policy_version.is_(None))):
                reevaluate(db, g, pack, pack)
            db.commit()
        for ev in list(db.scalars(select(CaseEvent).where(CaseEvent.kind == "POLICY", CaseEvent.effects_done.is_(False)).order_by(CaseEvent.id))):
            g = db.get(Grievance, ev.grievance_id)
            ev.effects_done = True  # committed together with the first message, so a repeat cannot send it again
            order = _transfer_work_order(db, g, ev)
            append_audit(db, actor="SYSTEM", agent="PolicyEngine", tool="apply_policy", record_id=g.id, trace_id=g.trace_id,
                         policy_rule=f"POLICY_{ev.data.get('to_version')}", summary=(ev.message + (f". {order}" if order else ""))[:500])
            if ev.data.get("moved") or ev.data.get("old_due_at") != ev.data.get("new_due_at"):
                notify_citizen(db, g, "policy_updated")
            if ev.data.get("asked"):
                notify_citizen(db, g, "info_needed")
            done += 1
    return done


# ---------- supplied versions ----------
def supplied_files(version: str, bad_master: str | None = None) -> dict[str, bytes]:
    """The organisers' folder. For the V3 error tests, only the master is replaced, in memory: the folders stay intact."""
    folder = SUPPLIED / version
    if not re_safe(version) or not folder.is_dir():
        raise PolicyConflict(f"No supplied update {version}")
    replace = None
    if bad_master:
        path = SUPPLIED / "invalid_V3" / bad_master
        if version != "V3" or bad_master not in invalid_names():
            raise PolicyConflict("Unknown test file")
        replace = {"categories": path}
    return read_folder(folder, replace)


def re_safe(version: str) -> bool:
    try:
        return version_number(version) > 0
    except PolicyError:
        return False


def supplied_versions() -> list[str]:
    return sorted((p.name for p in Path(SUPPLIED).glob("V*") if p.is_dir() and re_safe(p.name)), key=version_number)


def invalid_names() -> list[str]:
    return sorted(p.name for p in Path(SUPPLIED / "invalid_V3").glob("*.csv"))


__all__ = ["FILES", "PolicyConflict", "PolicyError", "active", "activate", "check", "effective_for", "reevaluate", "run_effects", "stamp", "supplied_files"]
