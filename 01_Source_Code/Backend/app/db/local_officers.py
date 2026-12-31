"""Test accounts for all 20 departments on this computer: a duty officer, a supervisor and a senior officer each.

    cd backend
    .venv\\Scripts\\python.exe -m app.db.local_officers            create what is missing (safe to repeat)
    .venv\\Scripts\\python.exe -m app.db.local_officers --rotate   new passwords for the accounts made by this script
    .venv\\Scripts\\python.exe -m app.db.local_officers --list     usernames only
    .venv\\Scripts\\python.exe -m app.db.local_officers --check    does every account exist, is it switched on, and does the saved password fit?
    .venv\\Scripts\\python.exe -m app.db.local_officers --reset water001      new random password for one account made by this script
    .venv\\Scripts\\python.exe -m app.db.local_officers --remember officer001 add a password you already know to the file (you are asked for it)

Every password is random and different. They are written to one file outside the project that only your Windows account can
read (C:\\Users\\<you>\\.pratisaad\\officer_accounts.txt), never to the screen, the log or the repository.
The file is arranged by department; the department names come from the database.
An account that already exists is never changed. Refuses to run on a server."""
import argparse
import getpass
import os
import secrets
import string
from pathlib import Path

from sqlalchemy import select

from app.config import settings
from app.db.local_officer import _local_only
from app.db.models import AuditLog, Department, Officer
from app.db.session import SessionLocal, init_db
from app.services.audit_chain import append_audit
from app.services.passwords import hash_password, verify_password
from app.services.vault import private_file

FILE = Path.home() / ".pratisaad" / "officer_accounts.txt"
DUTY = {"D001": "pwd001", "D002": "water001", "D003": "officer001", "D004": "health001", "D005": "electricity001", "D006": "revenue001", "D007": "rural001", "D008": "municipal001",
        "D009": "wcd001", "D010": "social001", "D011": "education001", "D012": "transport001", "D013": "agriculture001", "D014": "animal001", "D015": "food001", "D016": "police001",
        "D017": "women001", "D018": "child001", "D019": "disaster001", "D020": "district001"}
# The senior officers who deal with personal matters may open a protected identity (with a reason, in their own cases)
IDENTITY = {"D016", "D017", "D018", "D020"}
TITLE = {"DUTY": "Duty Officer", "SUPERVISOR": "Supervisor", "SENIOR": "Senior Officer"}
MARK = "Local test account {} created"


def accounts() -> list[tuple[str, str, str]]:
    """(department, level, username)"""
    out = []
    for dept, duty in DUTY.items():
        short = "sanitation" if dept == "D003" else duty.removesuffix("001")
        out += [(dept, "DUTY", duty), (dept, "SUPERVISOR", f"{short}.supervisor"), (dept, "SENIOR", f"{short}.senior")]
    return out


def _password() -> str:
    chars = string.ascii_letters + string.digits
    return "-".join("".join(secrets.choice(chars) for _ in range(5)) for _ in range(4))


def _saved(file: Path) -> dict[str, str]:
    if not file.exists():
        return {}
    known, out = {a[2] for a in accounts()}, {}
    for line in file.read_text(encoding="utf-8").splitlines():
        words = [] if line.startswith("#") else line.split()
        at = next((i for i, w in enumerate(words[:-1]) if w in known), None)  # the password follows the username, in this layout and in the older one
        if at is not None:
            out[words[at]] = words[at + 1]
    return out


def _write(file: Path, passwords: dict[str, str]) -> None:
    with SessionLocal() as db:
        names = {d.department_id: d.department_name for d in db.scalars(select(Department))}
    out = ["# PRATISAAD test officers on this computer only. Do not copy this file into the project or send it to anybody."]
    for dept in DUTY:
        rows = [f"{TITLE[level]:<16}{u:<26}{passwords[u]}" for d, level, u in accounts() if d == dept and u in passwords]
        if rows:
            out += ["", "", f"DEPARTMENT: {names[dept].upper().removesuffix(' DEPARTMENT')}", f"Department ID: {dept}", "", f"{'Designation':<16}{'Username':<26}Password", *rows]
    private_file(file, "\n".join(out) + "\n")


def check(file: Path = FILE) -> dict[str, str]:
    """username -> "ok" or what is wrong. Reads only."""
    _local_only()
    passwords, out = _saved(file), {}
    with SessionLocal() as db:
        for dept, level, name in accounts():
            o = db.scalar(select(Officer).where(Officer.username == name))
            out[name] = "missing" if o is None else "switched off" if not o.active else "other department or level" if (o.department_id, o.level or "DUTY") != (dept, level) else \
                "password not in the file" if name not in passwords else "ok" if verify_password(passwords[name], o.password_hash) else "the saved password does not fit"
    return out


def remember(name: str, password: str, file: Path = FILE) -> None:
    """Write a password that the user already has into the private file. The account itself is not changed."""
    _local_only()
    with SessionLocal() as db:
        o = db.scalar(select(Officer).where(Officer.username == name))
        if o is None or name not in {a[2] for a in accounts()} or not verify_password(password, o.password_hash):
            raise SystemExit("This is not the password of this account. Nothing was changed.")
    _write(file, _saved(file) | {name: password})


def seed(rotate: bool | str = False, file: Path = FILE) -> dict[str, list[str]]:
    _local_only()
    init_db()
    out: dict[str, list[str]] = {"created": [], "rotated": [], "kept": []}
    passwords = _saved(file)
    with SessionLocal() as db:
        for dept, level, name in accounts():
            d = db.get(Department, dept)
            if d is None:
                raise SystemExit(f"Department {dept} is not in the database. Start the backend once first.")
            o = db.scalar(select(Officer).where(Officer.username == name))
            pw = _password()
            if o is None and name != settings.admin_username.lower():
                db.add(Officer(username=name, name=f"{d.department_name}: {level.lower()} officer (test)", role="OFFICER", department_id=dept, talukas=[], level=level,
                               password_hash=hash_password(pw), can_view_identity=level == "SENIOR" and dept in IDENTITY))
                append_audit(db, actor="SYSTEM", agent="local_officers", tool="create_officer", summary=MARK.format(name) + f" (OFFICER, {dept}, {level})")
                out["created"].append(name)
            elif rotate in (True, name) and o is not None and db.scalar(select(AuditLog.id).where(AuditLog.agent == "local_officers", AuditLog.summary.startswith(MARK.format(name) + " (", autoescape=True))):
                o.password_hash = hash_password(pw)
                append_audit(db, actor="SYSTEM", agent="local_officers", tool="update_officer", summary=f"Local test account {name}: new password")
                out["rotated"].append(name)
            else:
                out["kept"].append(name)
                continue
            passwords[name] = pw
            _write(file, passwords)  # after each account: an interruption loses no password
    if passwords:
        _write(file, passwords)  # also brings a file in an older layout, or with an old department name, up to date
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Create local test officers for all departments")
    p.add_argument("--rotate", action="store_true", help="new passwords for the accounts this script made")
    p.add_argument("--list", action="store_true", help="show usernames, departments and levels")
    p.add_argument("--check", action="store_true", help="test every account against the saved passwords")
    p.add_argument("--reset", metavar="USERNAME", help="new password for one account")
    p.add_argument("--remember", metavar="USERNAME", help="save a password you already know in the private file")
    a = p.parse_args()
    if a.list:
        for row in accounts():
            print("{}  {:<11}{}".format(*row))
    elif a.check:
        r = check()
        print("\n".join(f"{n:<26}{s}" for n, s in r.items() if s != "ok") or "Nothing to repair.")
        print(f"{sum(s == 'ok' for s in r.values())} of {len(r)} accounts are ready. Passwords: {FILE}")
    elif a.remember:
        remember(a.remember, os.environ.get("LOCAL_OFFICER_PASSWORD") or getpass.getpass("Password: "))
        print(f"Saved in {FILE}")
    else:
        if a.reset and a.reset not in {x[2] for x in accounts()}:
            p.error("not one of the test accounts (see --list)")
        r = seed(a.reset or a.rotate)
        if a.reset and not r["rotated"]:
            raise SystemExit("This account was not made by this script. Reset it on the Officers page as administrator, or with app.db.local_officer.")
        print(f"Created {len(r['created'])}, new passwords {len(r['rotated'])}, left unchanged {len(r['kept'])}: {', '.join(r['kept']) or '-'}")
        print(f"The passwords are in {FILE} (only your account can read it).")
