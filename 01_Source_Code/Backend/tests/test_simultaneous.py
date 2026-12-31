"""Many citizens press send at one moment. This used to fail with "database is locked": one request held the audit lock and waited
for the database, while the request writing to the database waited for the audit lock."""
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select

from app.db.models import Grievance
from app.services.audit_chain import verify_chain

TEXTS = [f"{what} in {place} for ten days" for place in ("Biloli", "Degloor", "Kandhar", "Umri")
         for what in ("Garbage has not been collected near the market", "The streetlight near the school has not worked",
                      "Water is not coming near the temple")]


def _ready(client, n, text):
    token = client.post("/api/auth/register", json={"name": "Many Test", "phone": f"97333{n:05d}", "password": "citizen-pass"}).json()["token"]
    h = {"Authorization": f"Bearer {token}"}
    d = client.post("/api/intake/draft", headers=h, json={"text": text, "language_hint": "en"}).json()
    assert d["ready_to_submit"], d
    return h, {"draft_id": d["draft_id"], "draft": d["draft"], "channel": "web"}


def _send(client, ready):
    with ThreadPoolExecutor(12) as pool:
        return list(pool.map(lambda r: client.post("/api/intake/submit", headers=r[0], json=r[1]), ready))


def test_twelve_complaints_at_once_are_all_registered_and_processed(client, db):
    out = _send(client, [_ready(client, i, t) for i, t in enumerate(TEXTS)])
    assert [r.status_code for r in out] == [201] * 12, [r.text for r in out if r.status_code != 201]
    ids = {r.json()["grievance"]["id"] for r in out}
    assert len(ids) == 12
    for g in db.scalars(select(Grievance).where(Grievance.id.in_(ids))):
        assert g.gate_rule and g.gate_rule != "R0_PIPELINE_ERROR", g.id
    by_time = db.scalars(select(Grievance.id).where(Grievance.id.in_(ids)).order_by(Grievance.created_at)).all()
    assert by_time == sorted(ids)  # "newest first" and the numbers agree
    assert verify_chain(db)["ok"]


def test_reports_of_one_problem_at_once_end_in_one_group(client, db):
    out = _send(client, [_ready(client, 100 + i, "Garbage has not been collected for a week near the bus stand in Kinwat town") for i in range(4)])
    assert [r.status_code for r in out] == [201] * 4, [r.text for r in out if r.status_code != 201]
    groups = db.scalars(select(Grievance.incident_id).where(Grievance.id.in_([r.json()["grievance"]["id"] for r in out]))).all()
    assert len(set(groups)) == 1 and groups[0], groups
