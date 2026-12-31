"""A live server: no demonstration tools, no start without secrets, and nothing is lost or replaced by a restart."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.config import BACKEND_DIR, Settings, production_problems

GOOD = {"AUTH_SECRET": "a" * 40, "IDENTITY_KEY": "i" * 40, "CITIZEN_REF_SALT": "s" * 40, "CORS_ORIGINS": "https://pratisaad.example"}


def start(tmp: Path, code: str, **env) -> subprocess.CompletedProcess:
    """A fresh Python with the settings of a live server, as Render starts it."""
    base = {k: v for k, v in os.environ.items() if k in ("PATH", "SYSTEMROOT", "TEMP", "TMP", "USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA")}
    env = {**base, "RENDER": "true", "GOOGLE_API_KEY": "", "LANGFUSE_ENABLED": "false", "SLA_WATCHER_ENABLED": "false", "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1",
           "DATABASE_URL": f"sqlite:///{(tmp / 'live.db').as_posix()}", "UPLOAD_DIR": str(tmp / "up"), "EMBEDDING_CACHE_DIR": str(tmp / "cache"), "SLA_MODEL_DIR": str(tmp / "ml"),
           "DEMO_TAMPER_ENABLED": "true", "DEMO_TIME_TRAVEL": "true", **GOOD, **env}
    return subprocess.run([sys.executable, "-c", code], cwd=BACKEND_DIR, env=env, capture_output=True, text=True, encoding="utf-8", timeout=300)


READ = """
import json
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.main import app
from app.db.session import engine
from app.db.models import AuditLog
out = {}
with TestClient(app) as c:
    out["health"] = c.get("/api/health").json()
    r = c.post("/api/auth/register", json={"name": "Test Person", "phone": "9811111111", "password": "Only-a-test-2026"})
    out["register"] = r.status_code
    out["login"] = c.post("/api/auth/login", json={"phone": "9811111111", "password": "Only-a-test-2026"}).status_code
with engine.connect() as db:
    out["users"] = db.execute(text("select count(*) from users")).scalar()
    out["history"] = db.execute(text("select count(*) from history_cases")).scalar()
for sql in ("update audit_log set summary = 'x'", "delete from audit_log"):
    try:
        with engine.begin() as db:
            if not db.execute(text("select count(*) from audit_log")).scalar():
                db.execute(text("insert into audit_log (actor, summary, outcome, timestamp, prev_hash, hash) values ('SYSTEM', 'a', 'OK', '2026-01-01', '0', '1')"))
        with engine.begin() as db:
            db.execute(text(sql))
        out[sql[:6]] = "changed"
    except Exception as e:
        out[sql[:6]] = "append-only" if "append-only" in str(e) else str(e)[:200]
print("RESULT" + json.dumps(out))
"""


def result(p):
    assert p.returncode == 0, p.stderr[-1500:]
    return json.loads(p.stdout.split("RESULT")[1])


def test_a_live_server_keeps_its_data_and_has_no_demo_tools(tmp_path):
    one = result(start(tmp_path, READ))
    assert one["health"]["demo"] == {"time_travel": False, "tamper": False} and one["health"]["production"] is True  # although the variables say true
    assert (one["register"], one["login"], one["users"], one["history"]) == (201, 200, 1, 800), one
    assert one["update"] == one["delete"] == "append-only"
    two = result(start(tmp_path, READ))  # the restart
    assert (two["register"], two["login"], two["users"], two["history"]) == (409, 200, 1, 800), two  # same account, nothing seeded again


def test_a_live_server_does_not_start_without_its_secrets(tmp_path):
    p = start(tmp_path, READ, AUTH_SECRET="short-secret-value", IDENTITY_KEY="", CITIZEN_REF_SALT="pratisaad-demo-salt")
    assert p.returncode != 0 and all(n in p.stderr for n in ("AUTH_SECRET", "IDENTITY_KEY", "CITIZEN_REF_SALT")) and "short-secret-value" not in p.stderr
    assert not (tmp_path / "live.db").exists()


@pytest.mark.parametrize("change,name", [({"cors_origins": "http://localhost:3000"}, "CORS_ORIGINS"), ({"cors_origins": ""}, "CORS_ORIGINS"),
                                         ({"database_url": f"sqlite:///{(BACKEND_DIR / 'pratisaad.db').as_posix()}"}, "DATABASE_URL"), ({"upload_dir": BACKEND_DIR / "uploads"}, "UPLOAD_DIR")])
def test_unsafe_settings_are_named(tmp_path, change, name):
    good = {"auth_secret": "a" * 40, "identity_key": "i" * 40, "citizen_ref_salt": "s" * 40, "cors_origins": "https://pratisaad.example", "database_url": "sqlite:////data/pratisaad.db", "upload_dir": tmp_path}
    assert production_problems(Settings(_env_file=None, **good)) == []
    found = production_problems(Settings(_env_file=None, **{**good, **change}))
    assert len(found) == 1 and found[0].startswith(name)


def test_the_daily_copy_is_complete_and_old_ones_go(client, tmp_path, monkeypatch):
    import sqlite3

    from app.config import settings
    from app.jobs.backup import make_backup

    assert make_backup() is None  # switched off without BACKUP_DIR
    monkeypatch.setattr(settings, "backup_dir", tmp_path)
    monkeypatch.setattr(settings, "backup_keep", 2)
    for day in ("20200101", "20200102", "20200103"):
        (tmp_path / f"pratisaad-{day}.db").write_bytes(b"old")
    (tmp_path / "somebody-elses.db").write_bytes(b"keep")
    made = make_backup()
    assert make_backup() == made  # once a day
    with sqlite3.connect(made) as db:
        assert db.execute("select count(*) from history_cases").fetchone()[0] == 800
    assert sorted(p.name for p in tmp_path.iterdir()) == ["pratisaad-20200103.db", made.name, "somebody-elses.db"]
