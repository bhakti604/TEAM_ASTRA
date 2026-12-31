import os
import tempfile
from pathlib import Path

# Point the app at a throwaway database BEFORE anything imports app.config.
_TMP = Path(tempfile.mkdtemp(prefix="pratisaad-test-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_TMP / 'test.db').as_posix()}"
os.environ["AUTO_SEED"] = "false"
# Offline, deterministic AI stand-ins: tests never call Gemini or spend quota.
os.environ["LLM_PROVIDER"] = "fake"
os.environ["EMBEDDING_PROVIDER"] = "fake"
os.environ["IDENTITY_KEY"] = "test-identity-key"  # never touch the real key file
os.environ["RATE_LIMITS_ENABLED"] = "false"
os.environ["UPLOAD_DIR"] = str(_TMP / "uploads")
os.environ["LANGFUSE_ENABLED"] = "false"  # never send test traces to Langfuse
os.environ["SLA_WATCHER_ENABLED"] = "false"  # tests call the watcher directly
os.environ["SLA_MODEL_DIR"] = str(_TMP / "ml")  # never overwrite the real trained model

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db.seed import seed_all  # noqa: E402
from app.db.session import Base, SessionLocal, engine, init_db  # noqa: E402
from app.api.auth import require_citizen, require_filer, require_officer  # noqa: E402
from app.db.models import Grievance, User  # noqa: E402
from app.main import app  # noqa: E402
from app.services.access import Who  # noqa: E402
from app.services.passwords import hash_password  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def seeded_db():
    from app.db import models  # noqa: F401

    Base.metadata.drop_all(engine)
    init_db()
    with SessionLocal() as db:
        report = seed_all(db)
        u = User(name="Test Citizen", phone="9800000001", password_hash=hash_password("test-password"))
        db.add(u)
        db.commit()
        TEST_CITIZEN["id"] = u.id
    yield report


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s


TEST_CITIZEN: dict = {}


def _test_citizen():
    with SessionLocal() as s:
        u = s.get(User, TEST_CITIZEN["id"])
        s.expunge(u)
        return u


@pytest.fixture
def client():
    """Most tests are about the agents, not about logging in: this client acts as a signed-in citizen
    (the test citizen) AND a signed-in admin. Login itself is tested with `anon_client` in test_auth.py."""
    app.dependency_overrides[require_citizen] = app.dependency_overrides[require_filer] = _test_citizen
    app.dependency_overrides[require_officer] = lambda: Who(username="test-admin", name="Test admin", role="ADMIN", service=True)
    try:
        with TestClient(app) as c:
            yield c
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def anon_client():
    """A client with NO login overrides: real access control."""
    app.dependency_overrides.clear()
    with TestClient(app) as c:
        yield c


def own(gid: str) -> None:
    """Make the test citizen the owner of a case created through the officer API (for confirm/dispute tests)."""
    with SessionLocal() as s:
        s.get(Grievance, gid).user_id = TEST_CITIZEN["id"]
        s.commit()


AI = {"actor": "AI_SYSTEM", "agent": "ActionAgent", "model": "test-model", "confidence": 0.93,
      "reason": "test action"}
OFFICER = {"actor": "HUMAN_OFFICER", "officer_id": "OFF-01"}


@pytest.fixture(scope="module")
def own_db(tmp_path_factory):
    """A separate copy of the seeded database for one test module: policy versions only move forward, so tests that activate
    them must not change the database the other tests share."""
    import shutil

    from sqlalchemy import create_engine, event

    from app.services import policy

    path = tmp_path_factory.mktemp("own") / "own.db"
    engine.dispose()
    shutil.copyfile(_TMP / "test.db", path)
    eng = create_engine(f"sqlite:///{path.as_posix()}", connect_args={"check_same_thread": False})
    event.listen(eng, "connect", lambda conn, _: conn.execute("PRAGMA foreign_keys=ON"))
    SessionLocal.configure(bind=eng)
    policy._cache = None
    try:
        yield path
    finally:
        SessionLocal.configure(bind=engine)
        policy._cache = None
        eng.dispose()
