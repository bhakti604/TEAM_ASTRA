"""Who is signed in to the officer console, and which cases they may see.

- ADMIN     the bootstrap login from the server settings, or an officer account with role ADMIN: everything.
- OFFICER   one department (and optionally some talukas): only cases assigned to that department, or not yet
            assigned but belonging to it under the active policy, or where it has a task. Officers of the coordination cell (D020) see the district.
The same rule is applied to single cases (can_access) and lists (scope)."""
from dataclasses import dataclass, field

from fastapi import HTTPException
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import CaseTask, Category, Grievance


@dataclass(frozen=True)
class Who:
    username: str
    name: str
    role: str = "OFFICER"
    department_id: str | None = None
    talukas: list[str] = field(default_factory=list)
    level: str | None = None  # DUTY / SUPERVISOR / SENIOR
    can_view_identity: bool = False  # may open a protected identity in a case they lead, with a reason
    service: bool = False  # the machine token: the only caller that may act as AI_SYSTEM / SYSTEM

    @property
    def is_admin(self) -> bool:
        return self.role == "ADMIN"

    @property
    def sees_district(self) -> bool:
        return self.is_admin or (self.department_id == settings.escalation_department_id and not self.talukas)

    @property
    def is_senior(self) -> bool:
        """May decide a stopped hand-off or take over an escalated case."""
        return self.sees_district or self.level == "SENIOR"

    def view(self) -> dict:
        return {"username": self.username, "name": self.name, "role": self.role, "department_id": self.department_id,
                "talukas": self.talukas, "level": self.level, "senior": self.is_senior, "can_view_identity": self.can_view_identity}


def belongs_to(department_id: str):
    """Assigned to this department, or not assigned yet but its responsibility under the policy (or, for older cases, the category)."""
    mine = select(Category.category_id).where(Category.responsible_department_id == department_id)
    return or_(Grievance.assigned_dept == department_id,
               and_(Grievance.assigned_dept.is_(None), Grievance.policy_dept == department_id),
               and_(Grievance.assigned_dept.is_(None), Grievance.policy_dept.is_(None), Grievance.category_id.in_(mine)))


def lead_scope(who: Who) -> list:
    """The cases this officer's department is responsible for: words, messages, history, exports. Not the ones where it only has a task."""
    return scope(who, tasks=False)


def is_lead(db: Session, who: Who, g: Grievance) -> bool:
    return db.scalar(select(Grievance.id).where(Grievance.id == g.id, *lead_scope(who))) is not None


def scope(who: Who, tasks: bool = True) -> list:
    """WHERE clauses limiting a Grievance query to what this officer may see at all. With only a task in a case they get
    the short form without the citizen's words (api/grievances.py: limited_view)."""
    out = []
    if who.is_admin:
        return out
    if who.department_id != settings.escalation_department_id:
        out.append(belongs_to(who.department_id) if not tasks else
                   or_(belongs_to(who.department_id),
                       Grievance.id.in_(select(CaseTask.grievance_id).where(CaseTask.department_id == who.department_id,
                                                                            CaseTask.status != "CANCELLED"))))
    if who.talukas:  # a case given to this officer by name (an escalation) counts too, also when its place is not known
        out.append(or_(Grievance.taluka.in_(who.talukas), Grievance.assigned_officer == who.username))
    return out


def _log(db: Session, who: Who, action: str, reason: str, g: Grievance | None = None) -> None:
    from app.services import security  # local import: security reads the active policy

    security.denied(db, category="UNAUTHORIZED_ACCESS", actor="ADMIN" if who.is_admin else "OFFICER", actor_ref=who.username, action=action, reason=reason, g=g)


def scoped_grievance(db: Session, who: Who, gid: str, action: str = "open a case") -> Grievance:
    if db.get(Grievance, gid) is None:
        raise HTTPException(404, f"Grievance {gid} not found")
    g = db.scalar(select(Grievance).where(Grievance.id == gid, *scope(who)))
    if g is None:
        _log(db, who, action, "The case belongs to another department or taluka", db.get(Grievance, gid))
        raise HTTPException(403, "This case belongs to another department or taluka")
    return g


def case_grievance(db: Session, who: Who, gid: str, action: str = "read the full case") -> Grievance:
    """Everything beyond the short form: the words, the messages, the timeline, the "Why?" card."""
    g = scoped_grievance(db, who, gid, action)
    if not is_lead(db, who, g):
        why = "Your department only has a task in this case and gets what it needs with the task"
        _log(db, who, action, why, g)
        raise HTTPException(403, why)
    return g


def lead_grievance(db: Session, who: Who, gid: str, action: str = "change a case") -> Grievance:
    """For actions on the whole case. A department that only has a TASK in it may work on its task, not decide the case."""
    g = scoped_grievance(db, who, gid, action)
    if not who.sees_district and who.department_id != settings.escalation_department_id and (g.assigned_dept or g.policy_dept or who.department_id) != who.department_id:
        why = f"{g.id} is led by {g.assigned_dept or g.policy_dept}; your department only has a task in it"
        _log(db, who, action, why, g)
        raise HTTPException(403, why)
    return g


def require_scope(ok: bool, message: str = "Administrator access required", *, db: Session | None = None, who: Who | None = None, action: str = "",
                  g: Grievance | None = None) -> None:
    if not ok:
        if db is not None and who is not None:
            _log(db, who, action, message, g)
        raise HTTPException(403, message)
