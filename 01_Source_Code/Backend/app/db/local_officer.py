"""Create an officer account for testing on this computer.

    cd backend
    .venv\\Scripts\\python.exe -m app.db.local_officer --username officer001 --email officer@pratisaad.local --name "Test Officer" --department D003

The password is asked for (or read from LOCAL_OFFICER_PASSWORD) and stored only as a hash. It must not be written into this public
repository. Refuses to run on a server, and creating never changes an account that exists.

Forgot it? Only an account made by this script can be reset here (others: the Officers page, as administrator):

    .venv\\Scripts\\python.exe -m app.db.local_officer --reset-password --username officer001"""
import argparse
import getpass
import os

from pydantic import ValidationError
from sqlalchemy import and_, or_, select

from app.api.officers import OfficerIn
from app.config import settings
from app.db.models import AuditLog, Department, Officer
from app.db.session import SessionLocal, init_db
from app.services.audit_chain import append_audit
from app.services.passwords import hash_password


def _local_only() -> None:
    if not settings.database_url.startswith("sqlite") or os.environ.get("RENDER") or os.environ.get("VERCEL"):
        raise SystemExit("Only for a local SQLite database, not for a server.")


def create(username: str, email: str | None, name: str, department: str, password: str) -> str:
    _local_only()
    data = OfficerIn(username=username, name=name, department_id=department, password=password)  # the same rules as the Officers page
    email = email.strip().lower() if email else None
    init_db()
    with SessionLocal() as db:
        if db.get(Department, department) is None:
            raise SystemExit(f"Unknown department {department}")
        if data.username == settings.admin_username.lower() or db.scalar(select(Officer.id).where(or_(Officer.username == data.username, and_(Officer.email.is_not(None), Officer.email == email)))):
            raise SystemExit("This username or email is taken. Nothing was changed.")
        db.add(Officer(username=data.username, email=email, name=data.name, role="OFFICER", department_id=department, talukas=[], level="DUTY", password_hash=hash_password(password)))
        append_audit(db, actor="SYSTEM", agent="local_officer", tool="create_officer", summary=f"Local test account {data.username} created (OFFICER, {department})")
    return data.username


def reset_password(username: str, password: str) -> str:
    _local_only()
    name = username.strip().lower()
    init_db()
    with SessionLocal() as db:
        o = db.scalar(select(Officer).where(Officer.username == name))
        made_here = db.scalar(select(AuditLog.id).where(AuditLog.agent == "local_officer", AuditLog.tool == "create_officer",
                                                        AuditLog.summary.startswith(f"Local test account {name} created", autoescape=True)))
        if o is None or not made_here:
            raise SystemExit("No local test account with this username. Nothing was changed.")
        OfficerIn(username=o.username, name=o.name, department_id=o.department_id, password=password)  # the same password rules
        o.password_hash = hash_password(password)
        append_audit(db, actor="SYSTEM", agent="local_officer", tool="update_officer", summary=f"Local test account {name}: password reset")
    return name


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Create a local test officer")
    p.add_argument("--username", required=True)
    p.add_argument("--email")
    p.add_argument("--name", default="Test Officer")
    p.add_argument("--reset-password", action="store_true", help="new password for an account this script made")
    p.add_argument("--department", help="for example D003 (Sanitation)")
    a = p.parse_args()
    if not a.reset_password and not a.department:
        p.error("--department is needed to create an account")
    pw = os.environ.get("LOCAL_OFFICER_PASSWORD") or getpass.getpass("Password (min 12 characters): ")
    try:
        if a.reset_password:
            print("Password reset for", reset_password(a.username, pw))
        else:
            print("Created", create(a.username, a.email, a.name, a.department, pw))
    except ValidationError as e:
        raise SystemExit("; ".join(f"{x['loc'][0]}: {x['msg']}" for x in e.errors()))
