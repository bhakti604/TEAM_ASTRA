"""One grievance, several departments.

- Each department gets its own task with an owner, a deadline and a status. A task whose prerequisites are not done is
  WAITING and cannot be started; independent tasks run in parallel.
- Hand-offs are recorded. If a task comes back to a department that already had it, and nobody made progress in between
  (A -> B -> A, A -> B -> C -> A), or it wandered through four departments, the transfer is stopped and a senior officer decides.
- Safety work comes first. It is finished only with an explicit "the place is safe", and a supervisor checks it before the
  complaint can be resolved. Work on the surface waits for it.
- A missed task deadline goes to the department's supervisor, then to a senior officer.
- Each task carries a description made for that department. The citizen's own words are never copied into it.
- closure.py keeps the grievance open until every mandatory task is done."""
import re
import threading
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import Alert, CaseTask, Category, Department, Grievance, Officer, TaskTransfer, TaskUpdate
from app.db.session import begin_write
from app.services import escalation, policy, privacy
from app.services.actions import ActionError, Actor, alert_department
from app.services.audit_chain import append_audit
from app.services.issue_decomposition import ACTION, CHECK_CLEAN
from app.services.lifecycle import OPEN_STATUSES
from app.services.pii import mask_pii
from app.utils import iso, utcnow

_lock = threading.Lock()
FINISHED = ("DONE", "CANCELLED")
MAX_HOPS = 4
SENIOR = "Senior Officer, District Grievance Coordination Cell"


def _for_case(db: Session, gid: str) -> list[CaseTask]:
    return list(db.scalars(select(CaseTask).where(CaseTask.grievance_id == gid).order_by(CaseTask.id)))


def open_mandatory(db: Session, gid: str) -> list[CaseTask]:
    return [t for t in _for_case(db, gid) if t.mandatory and t.status not in FINISHED]


def _who(by: str) -> str:
    return "SYSTEM" if by == "SYSTEM" else "HUMAN_OFFICER"


def _note(db: Session, t: CaseTask, kind: str, note: str, by: str, at: datetime | None = None) -> None:
    db.add(TaskUpdate(task_id=t.id, grievance_id=t.grievance_id, kind=kind, note=note[:1000], by=by, at=at or utcnow()))


def unchecked_safety(db: Session, gid: str) -> list[CaseTask]:
    return [t for t in _for_case(db, gid) if t.safety and t.status == "DONE" and t.verification != "VERIFIED"]


def _waiting_for(db: Session, t: CaseTask) -> list[str]:
    return [d for d in t.depends_on or [] if (p := db.get(CaseTask, d)) is not None and p.status not in FINISHED]


def view(db: Session, t: CaseTask) -> dict:
    moves = db.scalars(select(TaskTransfer).where(TaskTransfer.task_id == t.id).order_by(TaskTransfer.id))
    dept = db.get(Department, t.department_id)
    waiting = _waiting_for(db, t)
    log = db.scalars(select(TaskUpdate).where(TaskUpdate.task_id == t.id).order_by(TaskUpdate.id))
    extra = {"description": t.description, "priority": t.priority or "MEDIUM", "safety": bool(t.safety), "verification": t.verification, "verified_by": t.verified_by,
             "verified_at": iso(t.verified_at), "completed_by": t.completed_by, "escalation_level": t.escalation_level or 0, "escalation_due_at": iso(t.escalation_due_at),
             "waiting": [{"id": p.id, "title": p.title, "department": db.get(Department, p.department_id).department_name} for p in (db.get(CaseTask, w) for w in waiting)],
             "updates": [{"kind": u.kind, "note": u.note, "by": u.by, "at": iso(u.at)} for u in log]}
    return {**extra, "id": t.id, "grievance_id": t.grievance_id, "title": t.title, "department_id": t.department_id, "department": dept.department_name,
            "owner": t.owner, "status": t.status, "depends_on": t.depends_on or [], "waiting_for": waiting, "state": _state(db, t), "mandatory": t.mandatory, "assigned_officer": t.assigned_officer,
            "created_at": iso(t.created_at), "updated_at": iso(t.updated_at or t.created_at), "created_by": t.created_by,
            "due_at": iso(t.due_at), "overdue": t.status not in FINISHED and t.due_at < utcnow(), "progress": t.progress, "progress_note": t.progress_note,
            "loop_stopped": t.loop_stopped, "completed_at": iso(t.completed_at),
            "transfers": [{"from": m.from_dept, "to": m.to_dept, "reason": m.reason, "by": m.by, "outcome": m.outcome, "at": iso(m.at)} for m in moves]}


def _state(db: Session, t: CaseTask) -> str:
    """What the screens show: STOPPED (hand-off loop), BLOCKED (a prerequisite is open), or the status itself."""
    if t.status in FINISHED:
        return t.status
    return "STOPPED" if t.loop_stopped else "BLOCKED" if _waiting_for(db, t) else t.status


def for_citizen(db: Session, g: Grievance) -> list[dict]:
    """Which department does what, in what order, and when. No officer names, notes or internal reasons."""
    names = {d.department_id: d.department_name for d in db.scalars(select(Department))}
    rows = [t for t in _for_case(db, g.id) if t.status != "CANCELLED"]
    by_id, out, now = {t.id: t for t in rows}, [], utcnow()
    for t in rows:
        state = _state(db, t)
        out.append({"department": names.get(t.department_id), "work": t.title if t.title in STANDARD_TITLES else None,
                    "state": "DONE" if state == "DONE" else "WAITING" if state == "BLOCKED" else "DECIDING" if state == "STOPPED" else "IN_PROGRESS" if t.status == "IN_PROGRESS" else "PLANNED",
                    "waiting_for": [names.get(by_id[w].department_id) for w in _waiting_for(db, t) if w in by_id], "safety": bool(t.safety), "checked": t.verification == "VERIFIED",
                    "again": t.verification == "REJECTED" and t.status != "DONE", "late": t.status not in FINISHED and t.due_at < now,
                    "expected": iso(t.due_at) if t.status not in FINISHED else None, "finished_at": iso(t.completed_at) if t.status == "DONE" else None})
    return out


def _give_to(db: Session, t: CaseTask, dept: Department, taluka: str | None) -> None:
    """The duty officer of that department for this taluka, by account; a label when no account covers it yet."""
    o = escalation.find_officer(db, dept.department_id, "DUTY", taluka)
    t.owner, t.assigned_officer = (o.name, o.username) if o else (f"{dept.department_name} - Duty Officer (Demo)", None)


def _tell(db: Session, g: Grievance, t: CaseTask, event: str, message: str, by: str, dept: str | None = None) -> None:
    alert_department(db, g, dept or t.department_id, event, Actor(actor="SYSTEM", agent="TaskBoard", trace_id=g.trace_id, reason=f"Task {t.id}"), message,
                     extra={"task_id": t.id, "task_due_at": iso(t.due_at), "requested_by": by})


PRIORITY = {"high": "HIGH", "low": "LOW"}


def _describe(g: Grievance, title: str, waits: bool) -> str:
    """What the department needs: the work and the place. In a personal matter only the taluka; the rest comes from the leading department."""
    if privacy.topics_of(g):
        return f"{title}. Taluka {g.taluka or 'not known'}. Ask the leading department for anything else you need."
    where = ", ".join(x for x in (g.locality, f"taluka {g.taluka}" if g.taluka else None) if x) or "place not known yet: ask the leading department"
    landmark = (g.answers or {}).get("landmark")
    return f"{title}. Place: {where}" + (f" (near {landmark})" if isinstance(landmark, str) else "") + "." + \
        (" Start only when the work before it is finished and the place is declared safe." if waits else "")


def several_actions(db: Session, g: Grievance, actions: list[str]) -> list[dict]:
    """One problem with more than one thing to do ("the bin overflows and garbage lies on the road"): each action is a task of the same
    department, and a last one checks the place. The complaint cannot be resolved while one of them is open (closure.py)."""
    eff = policy.effective_for(db, g)
    if eff is None or len(actions) < 2:
        return []
    items = [{"title": a, "department_id": eff.department_id, "depends_on": []} for a in actions]
    return items + [{"title": CHECK_CLEAN, "department_id": eff.department_id, "depends_on": list(range(len(items)))}]


def auto_plan(db: Session, g: Grievance, relationship: str = "single", actions: list[str] | None = None) -> list[CaseTask]:
    """A danger that needs more than one department does not wait for somebody to press a button: the linked tasks are made at
    once, and the people who review the case can change them. The same holds when the citizen described one incident with damage for
    several departments, or one problem with several things to do. Everything else stays a suggestion."""
    if g.status not in OPEN_STATUSES or privacy.topics_of(g) or _for_case(db, g.id):
        return []
    plan = suggest_plan(db, g)
    departments = {p["department_id"] for p in plan}
    if (len(departments) < 2 or relationship == "same_problem") and (own := several_actions(db, g, actions or [])):
        return create_plan(db, g, own, "SYSTEM")
    if relationship == "one_incident" and len(departments) >= 2:
        return create_plan(db, g, plan, "SYSTEM")
    if not any(p["safety"] for p in plan) or len({p["department_id"] for p in plan}) < 2:
        return []
    return create_plan(db, g, plan, "SYSTEM")


def create_plan(db: Session, g: Grievance, items: list[dict], by: str) -> list[CaseTask]:
    """items: {title, department_id, depends_on: [task id, or position in this list], mandatory, due_days, description, priority, safety}. All or nothing."""
    if g.status not in OPEN_STATUSES:
        raise ActionError(409, f"{g.id} is {g.status}; tasks can be added only while it is open")
    begin_write(db)
    with _lock:
        existing = {t.id: t for t in _for_case(db, g.id)}
        last = db.scalar(select(CaseTask.id).order_by(CaseTask.id.desc()).limit(1))
        n = int(last.split("-")[1]) if last else 0
        eff, now, made = policy.effective_for(db, g), utcnow(), []
        for pos, it in enumerate(items):
            dept = db.get(Department, it["department_id"])
            if dept is None:
                raise ActionError(422, f"Unknown department {it['department_id']}")
            title = mask_pii(" ".join(it["title"].split()))[0]
            if any(t.title.lower() == title.lower() and t.department_id == dept.department_id and t.status not in FINISHED for t in [*existing.values(), *made]):
                raise ActionError(409, f"{dept.department_name} already has the task '{title}' on this case")
            needs = []
            for d in it.get("depends_on") or []:
                if isinstance(d, int):
                    if not 0 <= d < pos:
                        raise ActionError(422, f"Task {pos + 1} may only wait for a task listed before it")
                    needs.append(made[d].id)
                elif d in existing:
                    needs.append(d)
                else:
                    raise ActionError(422, f"{d} is not a task of {g.id}")
            n += 1
            days = it.get("due_days") or (eff.sla_days if eff else 7)
            t = CaseTask(id=f"TSK-{n:05d}", grievance_id=g.id, title=title, department_id=dept.department_id, owner="", depends_on=list(dict.fromkeys(needs)),
                         mandatory=it.get("mandatory", True), due_at=now + timedelta(days=days), created_by=by, progress=0, loop_stopped=False, status="READY",
                         safety=bool(it.get("safety")), priority="CRITICAL" if it.get("safety") else it.get("priority") or PRIORITY.get(g.urgency, "MEDIUM"),
                         description=mask_pii(it["description"].strip())[0] if (it.get("description") or "").strip() else _describe(g, title, bool(needs)))
            _give_to(db, t, dept, g.taluka)
            db.add(t)
            db.flush()
            t.status = "WAITING" if _waiting_for(db, t) else "READY"
            _note(db, t, "CREATED", f"For {dept.department_name}" + (f", after {', '.join(needs)}" if needs else ""), by, now)
            made.append(t)
        append_audit(db, actor=_who(by), agent=by, tool="create_tasks", record_id=g.id, trace_id=g.trace_id,
                     summary=("Tasks: " + "; ".join(f"{t.id} {t.department_id} '{t.title}'" + (f" after {', '.join(t.depends_on)}" if t.depends_on else "") for t in made))[:500])
    for t in made:
        _tell(db, g, t, "TASK_READY" if t.status == "READY" else "TASK_WAITING",
              f"{t.id} for {g.id}: {t.title}." + (f" Do not start before {', '.join(t.depends_on)} is done." if t.status == "WAITING" else " You can start now."), by)
    return made


def _open_task(t: CaseTask) -> None:
    if t.status in FINISHED:
        raise ActionError(409, f"{t.id} is already {t.status.lower()}")


def update(db: Session, t: CaseTask, action: str, note: str, by: str, *, worker: str | None = None, safety_clear: bool = False) -> list[str]:
    """start / progress / complete / cancel. Returns the tasks that became ready because of it.
    worker: display name when `by` is an officer of the task's own department: whoever does the work becomes its owner."""
    _open_task(t)
    g = db.get(Grievance, t.grievance_id)
    note = mask_pii(note.strip())[0]
    if action != "cancel":
        if t.loop_stopped:
            raise ActionError(409, f"{t.id} was passed back and forth. A senior officer must decide first who does it")
        if waiting := _waiting_for(db, t):
            raise ActionError(409, f"{t.id} cannot start yet: it waits for " + ", ".join(f"{w} ({db.get(CaseTask, w).title})" for w in waiting))
    if action == "start":
        if t.status == "IN_PROGRESS":
            raise ActionError(409, f"{t.id} has already started")
        t.status = "IN_PROGRESS"  # a click is not progress: it does not reset the hand-off history
    elif action == "progress":
        t.status, t.progress, t.progress_note = "IN_PROGRESS", t.progress + 1, note
    elif action == "complete":
        if t.safety and not safety_clear:
            raise ActionError(422, f"{t.id} is safety work. Confirm that the place is safe before you finish it: other departments start because of it")
        t.status, t.progress, t.progress_note, t.completed_at = "DONE", t.progress + 1, note, utcnow()
        t.completed_by, t.verification, t.verified_by, t.verified_at, t.escalation_due_at = by, "PENDING", None, None, None
    else:
        t.status, t.progress_note, t.completed_at = "CANCELLED", note, utcnow()
    if worker and action != "cancel":
        t.owner, t.assigned_officer = worker, by
    _note(db, t, {"start": "STARTED", "progress": "PROGRESS", "complete": "DONE", "cancel": "CANCELLED"}[action], note + (" The place is safe." if t.safety and action == "complete" else ""), by)
    ready = []
    if t.status in FINISHED:
        db.flush()
        for other in _for_case(db, g.id):
            if other.status == "WAITING" and t.id in (other.depends_on or []) and not _waiting_for(db, other):
                other.status = "READY"
                _note(db, other, "READY", f"{t.id} is finished: this task can start", "SYSTEM")
                ready.append(other)
    append_audit(db, actor="HUMAN_OFFICER", agent=by, tool=f"task_{action}", record_id=g.id, trace_id=g.trace_id,
                 summary=f"{t.id} ({t.department_id}) {action}: {note or '-'}" + (f". Now ready: {', '.join(r.id for r in ready)}" if ready else ""))
    for r in ready:
        _tell(db, g, r, "TASK_READY", f"{r.id} for {g.id}: {r.title}. Everything it waited for is finished: you can start now.", by)
    if action == "complete" and t.safety:
        _tell(db, g, t, "TASK_TO_VERIFY", f"{t.id} of {g.id}: safety work is reported as finished. A supervisor must check it before the complaint can be resolved.", by)
        db.add(Alert(type="TASK_TO_VERIFY", grievance_id=g.id, message=f"{t.id} '{t.title}' ({t.department_id}): a supervisor must check the safety work"))
        db.commit()
    if t.status in FINISHED and not open_mandatory(db, g.id) and g.status in OPEN_STATUSES:
        db.add(Alert(type="TASKS_DONE", grievance_id=g.id, message=f"All mandatory tasks of {g.id} are finished. An officer can check the result and resolve the case."))
        db.commit()
    return [r.id for r in ready]


def _holders(db: Session, t: CaseTask) -> list[str]:
    """Departments that had the task since the last real progress or senior decision, oldest first."""
    out: list[str] = []
    for m in db.scalars(select(TaskTransfer).where(TaskTransfer.task_id == t.id).order_by(TaskTransfer.id)):
        if m.outcome == "DECIDED":
            out = [m.to_dept]
        elif m.outcome == "MOVED" and m.progress == t.progress:
            out = (out or [m.from_dept]) + [m.to_dept]
        elif m.outcome == "MOVED":
            out = []
    return out or [t.department_id]


def transfer(db: Session, t: CaseTask, to_dept: str, reason: str, by: str, *, senior: bool) -> CaseTask:
    _open_task(t)
    dept = db.get(Department, to_dept)
    if dept is None:
        raise ActionError(422, f"Unknown department {to_dept}")
    g, reason = db.get(Grievance, t.grievance_id), mask_pii(reason.strip())[0]
    if t.loop_stopped and not senior:
        raise ActionError(409, f"{t.id} is stopped. Only a senior officer can decide who does it")
    if to_dept == t.department_id and not t.loop_stopped:
        raise ActionError(422, f"{t.id} is already with {dept.department_name}")
    holders = _holders(db, t)
    row = TaskTransfer(task_id=t.id, from_dept=t.department_id, to_dept=to_dept, reason=reason, by=by, progress=t.progress, outcome="MOVED")
    if t.loop_stopped:
        row.outcome, t.loop_stopped = "DECIDED", False
    elif to_dept in holders or len(holders) >= MAX_HOPS:
        path = " -> ".join([*holders, to_dept])
        senior_officer = escalation.find_officer(db, settings.escalation_department_id, "SENIOR", g.taluka)
        row.outcome, t.loop_stopped = "STOPPED", True
        t.owner, t.assigned_officer = (f"{senior_officer.name} (Senior Officer)", senior_officer.username) if senior_officer else (SENIOR, None)
        db.add(row)
        message = f"{t.id} ({t.department_id}) of {g.id} was handed on without progress: {path}. The transfer is stopped; the senior officer decides who does it."
        db.add(Alert(type="HANDOFF_LOOP", grievance_id=g.id, message=message, explanation={"task_id": t.id, "path": [*holders, to_dept], "last_reason": reason}))
        append_audit(db, actor="SYSTEM", agent="TaskBoard", tool="transfer_task", record_id=g.id, trace_id=g.trace_id, outcome="BLOCKED",
                     policy_rule="HANDOFF_LOOP: a task may not return to a department without progress", summary=message[:500])
        _tell(db, g, t, "HANDOFF_LOOP", message, by, settings.escalation_department_id)
        raise ActionError(409, message)
    db.add(row)
    _note(db, t, "TRANSFER", f"{row.from_dept} -> {to_dept}: {reason}", by)
    t.department_id = dept.department_id
    _give_to(db, t, dept, g.taluka)
    t.status = "WAITING" if _waiting_for(db, t) else "READY"
    append_audit(db, actor="HUMAN_OFFICER", agent=by, tool="transfer_task", record_id=g.id, trace_id=g.trace_id,
                 summary=f"{t.id}: {row.from_dept} -> {to_dept} ({'senior decision' if row.outcome == 'DECIDED' else 'hand-off'}). {reason}"[:500])
    _tell(db, g, t, "TASK_READY" if t.status == "READY" else "TASK_WAITING", f"{t.id} for {g.id} is now yours: {t.title}. Reason: {reason}", by)
    return t


def verify(db: Session, t: CaseTask, ok: bool, note: str, by: str) -> list[str]:
    """A supervisor looks at finished work. Refused work is open again, and what waited for it waits again."""
    if t.status != "DONE":
        raise ActionError(409, f"{t.id} is not finished yet")
    if t.verification in ("VERIFIED", "REJECTED"):
        raise ActionError(409, f"{t.id} was already checked by {t.verified_by}")
    if by == t.completed_by:
        raise ActionError(403, "The person who finished the work cannot check it")
    g, note = db.get(Grievance, t.grievance_id), mask_pii(note.strip())[0]
    if g.status not in OPEN_STATUSES:
        raise ActionError(409, f"{g.id} is {g.status}")
    t.verification, t.verified_by, t.verified_at = "VERIFIED" if ok else "REJECTED", by, utcnow()
    _note(db, t, t.verification, note, by)
    back = []
    if not ok:
        t.status, t.completed_at = "IN_PROGRESS", None
        db.flush()
        for other in _for_case(db, g.id):
            if other.status in ("READY", "IN_PROGRESS") and t.id in (other.depends_on or []):
                if other.status == "READY":
                    other.status = "WAITING"
                _note(db, other, "PROGRESS", f"Waits again: {t.id} did not pass the check", "SYSTEM")
                back.append(other)
    append_audit(db, actor="HUMAN_OFFICER", agent=by, tool="verify_task", record_id=g.id, trace_id=g.trace_id, summary=f"{t.id} {t.verification}: {note or '-'}"[:500])
    if not ok:
        _tell(db, g, t, "TASK_REJECTED", f"{t.id} of {g.id} did not pass the check: {note}. It is open again.", by)
        for o in back:
            _tell(db, g, o, "TASK_WAITING", f"{o.id} for {g.id}: stop, {t.id} is open again.", by)
    return [o.id for o in back]


def reassign(db: Session, t: CaseTask, username: str, reason: str, by: str) -> CaseTask:
    """Inside the department. Another department needs a transfer, which is checked for loops."""
    _open_task(t)
    g, reason = db.get(Grievance, t.grievance_id), mask_pii(reason.strip())[0]
    o = db.scalar(select(Officer).where(Officer.username == username, Officer.active.is_(True)))
    if o is None or o.department_id != t.department_id:
        raise ActionError(422, f"{username} is not an active officer of {t.department_id}")
    if o.talukas and g.taluka not in o.talukas:
        raise ActionError(422, f"{o.name} does not work in {g.taluka or 'an unknown taluka'}")
    if t.assigned_officer == o.username:
        raise ActionError(409, f"{t.id} is already with {o.name}")
    before, t.owner, t.assigned_officer = t.owner, o.name, o.username
    _note(db, t, "REASSIGNED", f"{before} -> {o.name}: {reason}", by)
    append_audit(db, actor="HUMAN_OFFICER", agent=by, tool="reassign_task", record_id=g.id, trace_id=g.trace_id, summary=f"{t.id}: {before} -> {o.username}. {reason}"[:500])
    _tell(db, g, t, "TASK_REASSIGNED", f"{t.id} for {g.id} is now with {o.name}: {t.title}.", by)
    return t


def ask(db: Session, t: CaseTask, text: str, by: str, *, answer: bool = False) -> None:
    """A question about the task to the department that leads the case, or its answer."""
    if not answer:
        _open_task(t)
    g, text = db.get(Grievance, t.grievance_id), mask_pii(text.strip())[0]
    lead = g.assigned_dept or g.policy_dept or settings.escalation_department_id
    _note(db, t, "ANSWER" if answer else "CLARIFICATION", text, by)
    append_audit(db, actor="HUMAN_OFFICER", agent=by, tool="answer_question" if answer else "ask_question", record_id=g.id, trace_id=g.trace_id, summary=f"{t.id}: {text}"[:500])
    if not answer:
        db.add(Alert(type="TASK_QUESTION", grievance_id=g.id, message=f"{t.id} ({t.department_id}) asks: {text}"))
    _tell(db, g, t, "TASK_ANSWER" if answer else "TASK_QUESTION", f"{t.id} of {g.id}: {text}", by, None if answer else lead)


def assist(db: Session, t: CaseTask, item: dict, blocking: bool, by: str) -> CaseTask:
    """Ask another department for help with this task: a linked task of its own. blocking = this task waits for it."""
    _open_task(t)
    if item["department_id"] == t.department_id:
        raise ActionError(422, "Choose another department")
    g = db.get(Grievance, t.grievance_id)
    new = create_plan(db, g, [item], by)[0]
    if blocking:
        t.depends_on = [*(t.depends_on or []), new.id]
        if t.status == "READY":
            t.status = "WAITING"
    _note(db, t, "ASSISTANCE", f"{new.id} asked from {new.department_id}: {new.title}" + (" (this task waits for it)" if blocking else ""), by)
    append_audit(db, actor="HUMAN_OFFICER", agent=by, tool="request_assistance", record_id=g.id, trace_id=g.trace_id,
                 summary=f"{t.id} asked {new.department_id} for help: {new.id}" + (", waits for it" if blocking else ""))
    return new


STEP_HOURS = 24  # how long a supervisor has before a senior officer is told


def check_overdue(db: Session, now: datetime, only: str | None = None) -> int:
    """A missed task deadline: an alert, the department's supervisor, and a day later a senior officer. Each step happens once."""
    n = 0
    q = select(CaseTask).join(Grievance, Grievance.id == CaseTask.grievance_id).where(CaseTask.status.not_in(FINISHED), CaseTask.due_at <= now, Grievance.status.in_(OPEN_STATUSES))
    for t in list(db.scalars(q.where(CaseTask.grievance_id == only) if only else q)):
        key = f"TASK_OVERDUE:{t.id}:{iso(t.due_at)}"
        if db.scalar(select(Alert.id).where(Alert.key == key)) is None:
            db.add(Alert(type="TASK_OVERDUE", grievance_id=t.grievance_id, key=key, message=f"{t.id} '{t.title}' ({t.department_id}) missed its deadline"))
            n += 1
        level = t.escalation_level or 0
        if level == 0 or (level == 1 and t.escalation_due_at and t.escalation_due_at <= now):
            _escalate(db, t, level + 1, now)
    return n


def _escalate(db: Session, t: CaseTask, level: int, now: datetime) -> None:
    """The work stays with the officer who has it; the next level is told and can reassign, help or take over."""
    g = db.get(Grievance, t.grievance_id)
    rank, dept = "SUPERVISOR" if level == 1 else "SENIOR", t.department_id
    o = escalation.find_officer(db, dept, rank, g.taluka)
    if o is None and level == 2:
        dept = settings.escalation_department_id
        o = escalation.find_officer(db, dept, rank, g.taluka)
    name = o.name if o else f"{rank.title()} of {dept}"
    t.escalation_level, t.escalation_due_at = level, now + timedelta(hours=STEP_HOURS) if level == 1 else None
    _note(db, t, "ESCALATED", f"Deadline missed: {rank.lower()} {name} was told", "SYSTEM", now)
    db.add(Alert(type="TASK_ESCALATED", grievance_id=g.id, key=f"TASK_ESC:{t.id}:{level}", message=f"{t.id} '{t.title}' ({t.department_id}) is late: {name} ({rank.lower()}) must step in"))
    append_audit(db, actor="SYSTEM", agent="TaskBoard", tool="escalate_task", record_id=g.id, trace_id=g.trace_id, policy_rule=f"TASK_DEADLINE: level {level}",
                 summary=f"{t.id} missed its deadline {iso(t.due_at)}: {name} ({rank.lower()}, {dept}) was told")
    _tell(db, g, t, "TASK_ESCALATED", f"{t.id} of {g.id} is late: {t.title}. {name}, please step in.", "SYSTEM", dept)


# ---------- suggested plan ----------
SAFETY_TITLE = "Switch off and make the electrical cable safe"
# (pattern, category whose department does it, task title, group). "buried" work must be finished before the surface is repaired.
_PARTS = [
    (r"(electric\w*|power|live|exposed|bare|naked|hanging|broken|fallen)\W+(\w+\W+){0,2}(wire|cable|power line)|(wire|cable)s?\W+(\w+\W+){0,2}(exposed|hanging|bare|open|spark)|(वीज|विजेची|विजेच्या|विद्युत|बिजली)[^।.]{0,20}(तार|केबल|वायर)|(उघडी|खुली|नंगी|तुटलेली) (तार|केबल|वायर)",
     "C010", SAFETY_TITLE, "safety"),
    (r"\bpipe|water leak|leaking water|pipeline|पाइप|पाईप|जलवाहिनी", "C003", "Repair the water pipe", "buried"),
    (r"\bdrain|\bsewer|sewage|gutter|नाली|गटार|नाला|मलनि", "C008", "Clear and repair the drain", "buried"),
    (r"pothole|\broad|street surface|खड्ड|रस्ता|रस्त्या|सड़क|गड्ढ", "C001", "Repair the road surface", "surface"),
    (r"street ?light|lamp post|light pole|पथदिव|दिवे|स्ट्रीट ?लाइट|बत्ती", "C009", "Inspect and repair the streetlight", "parallel"),
    (r"\btrees?\b|झाड|पेड़", "C034", "Remove the tree or branch", "parallel"),
    (r"garbage|\bwaste\b|कचर|कूड़", "C006", "Clear the waste", "parallel"),
]


STANDARD_TITLES = {p[2] for p in _PARTS} | set(ACTION.values()) | {CHECK_CLEAN}


def suggest_plan(db: Session, g: Grievance) -> list[dict]:
    """Rules, not a decision: an officer edits and approves it. Empty when only one department is needed."""
    text, pack = f"{g.raw_text} {g.description or ''}".lower(), policy.active(db)
    found = [(cid, title, group) for pat, cid, title, group in _PARTS if re.search(pat, text) and cid in pack.categories]
    found.sort(key=lambda x: ("safety", "buried", "surface", "parallel").index(x[2]))
    if len(found) < 2:
        return []
    first = [i for i, x in enumerate(found) if x[2] in ("safety", "buried")]
    out = []
    for cid, title, group in found:
        e = pack.effective(cid, g.taluka)
        out.append({"title": title, "department_id": e.department_id, "department": pack.departments[e.department_id], "due_days": min(e.sla_days, 1) if group == "safety" else e.sla_days, "mandatory": True, "safety": group == "safety",
                    "depends_on": first if group == "surface" else [], "category": db.get(Category, cid).subcategory})
    return out
