"""Webhooks, email and text messages against real local servers; and the honest SIMULATED state without them."""
import hashlib
import hmac
import json
import socketserver
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

import pytest

from app.config import settings
from app.db.models import Alert, WebhookEvent
from app.db.session import SessionLocal
from app.services.webhooks import retry_failed


class _Http(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.got.append((self.path, dict(self.headers), body))
        self.send_response(self.server.code)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *a):
        pass


@pytest.fixture
def http():
    srv = HTTPServer(("127.0.0.1", 0), _Http)
    srv.got, srv.code = [], 200
    srv.url = f"http://127.0.0.1:{srv.server_port}"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()


class _Smtp(socketserver.StreamRequestHandler):
    def handle(self):
        self.wfile.write(b"220 test\r\n")
        data = False
        for raw in self.rfile:
            line = raw.decode("utf-8", "ignore").rstrip("\r\n")
            if data:
                if line == ".":
                    data = False
                    self.wfile.write(b"250 ok\r\n")
                else:
                    self.server.mail.append(line)
            elif line.upper() == "DATA":
                data = True
                self.wfile.write(b"354 go\r\n")
            elif line.upper() == "QUIT":
                self.wfile.write(b"221 bye\r\n")
                return
            else:
                self.server.mail.append(line)
                self.wfile.write(b"250 ok\r\n")


@pytest.fixture
def smtp(monkeypatch):
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _Smtp)
    srv.mail = []
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    for k, v in {"smtp_host": "127.0.0.1", "smtp_port": srv.server_address[1], "smtp_from": "cell@example.org", "smtp_starttls": False}.items():
        monkeypatch.setattr(settings, k, v)
    yield srv
    srv.shutdown()


def _file(client, text="Garbage not collected in Itwara, Nanded", contact=None):
    d = client.post("/api/intake/draft", json={"text": text}).json()
    return client.post("/api/intake/submit", json={"draft_id": d["draft_id"], "draft": d["draft"], "contact": contact}).json()["grievance"]


def _notes(client, gid):
    return {(n["event"], n["channel"]): n for n in client.get(f"/api/grievances/{gid}/notifications").json()}


def test_nothing_configured_is_reported_as_simulated(client):
    g = _file(client, contact="a.citizen@example.org")
    notes = _notes(client, g["id"])
    assert {n["status"] for (_, ch), n in notes.items() if ch == "email"} == {"SIMULATED"}
    assert {n["status"] for (_, ch), n in notes.items() if ch == "in_app"} == {"SENT"}
    events = client.get("/mock-webhooks/events").json()
    assert events and events[0]["delivery"] == "SIMULATED"


def test_webhook_is_really_posted_and_signed(client, http, monkeypatch):
    monkeypatch.setattr(settings, "webhook_urls", {"D020": http.url + "/d020"})
    monkeypatch.setattr(settings, "webhook_secret", "s3cret")
    g = _file(client)
    r = client.post(f"/api/grievances/{g['id']}/escalate", json={"reason": "Repeated"}).json()
    assert r["escalation"]["delivery"] == "DELIVERED"
    path, headers, body = http.got[-1]
    payload = json.loads(body)
    assert path == "/d020" and payload["grievance_id"] == g["id"] and payload["event"] == "ESCALATION"
    assert headers["X-Pratisaad-Signature"] == "sha256=" + hmac.new(b"s3cret", body, hashlib.sha256).hexdigest()
    assert "raw_text" not in payload and "contact" not in payload


def test_failed_webhook_keeps_the_case_safe_alerts_and_is_retried(client, http, monkeypatch):
    monkeypatch.setattr(settings, "webhook_url", http.url + "/{department_id}")
    http.code = 500
    g = _file(client)
    r = client.post(f"/api/grievances/{g['id']}/escalate", json={"reason": "Repeated"})
    assert r.status_code == 200 and r.json()["escalation"]["delivery"] == "FAILED" and r.json()["escalation"]["received"] is False
    eid = r.json()["escalation"]["event_id"]
    with SessionLocal() as s:
        assert s.query(Alert).filter(Alert.key == f"WEBHOOK_FAILED:{eid}").count() == 1
        http.code = 200
        assert retry_failed(s)["delivered"] >= 1
        assert s.get(WebhookEvent, eid).status == "DELIVERED" and s.get(WebhookEvent, eid).attempts == 2


def test_unreachable_department_server(client, monkeypatch):
    monkeypatch.setattr(settings, "webhook_urls", {"D020": "http://127.0.0.1:9/none"})
    monkeypatch.setattr(settings, "webhook_timeout_s", 1.0)
    g = _file(client)
    r = client.post(f"/api/grievances/{g['id']}/escalate", json={"reason": "Repeated"}).json()
    assert r["escalation"]["delivery"] == "FAILED"
    with SessionLocal() as s:  # do not leave it for other tests to retry
        s.query(WebhookEvent).filter(WebhookEvent.status == "FAILED").update({"attempts": 99})
        s.commit()


def test_email_is_really_sent(client, smtp):
    g = _file(client, contact="a.citizen@example.org")
    note = next(n for (e, ch), n in _notes(client, g["id"]).items() if ch == "email")
    assert note["status"] == "SENT" and note["provider"] == "smtp"
    mail = "\n".join(smtp.mail)
    assert "a.citizen@example.org" in mail and "PRATISAAD" in mail


def test_whatsapp_request_and_refusal(client, http, monkeypatch):
    for k, v in {"twilio_api_base": http.url, "twilio_account_sid": "AC1", "twilio_auth_token": "t", "twilio_whatsapp_from": "+14155550100"}.items():
        monkeypatch.setattr(settings, k, v)
    http.code = 201
    g = _file(client, contact="9876501234")
    assert next(n for (e, ch), n in _notes(client, g["id"]).items() if ch == "whatsapp")["status"] == "SENT"
    form = parse_qs(http.got[-1][2].decode())
    assert form["To"] == ["whatsapp:+919876501234"] and http.got[-1][0].endswith("/Accounts/AC1/Messages.json")
    http.code = 401
    g = _file(client, contact="9876501234")
    note = next(n for (e, ch), n in _notes(client, g["id"]).items() if ch == "whatsapp")
    assert note["status"] == "FAILED"


def test_password_reset_code_flow(anon_client, http, monkeypatch):
    from app.services import ratelimit

    ratelimit.reset()
    c = anon_client
    c.post("/api/auth/register", json={"name": "Reset Me", "phone": "9870000002", "password": "old-password"})
    old = c.post("/api/auth/login", json={"phone": "9870000002", "password": "old-password"}).json()["token"]
    assert c.post("/api/auth/code", json={"phone": "9870000002", "purpose": "reset"}).status_code == 503  # no provider: say so
    for k, v in {"twilio_api_base": http.url, "twilio_account_sid": "AC1", "twilio_auth_token": "t", "twilio_sms_from": "+14155550100"}.items():
        monkeypatch.setattr(settings, k, v)
    r = c.post("/api/auth/code", json={"phone": "9870000002", "purpose": "reset"})
    assert r.status_code == 202 and r.json() == {"sent": True}  # the code is never in the response
    n = len(http.got)
    assert c.post("/api/auth/code", json={"phone": "9870009999", "purpose": "reset"}).json() == {"sent": True} and len(http.got) == n
    code = parse_qs(http.got[-1][2].decode())["Body"][0].split(": ")[1][:6]
    wrong = "000000" if code != "000000" else "111111"
    assert c.post("/api/auth/reset", json={"phone": "9870000002", "code": wrong, "password": "new-password"}).status_code == 400
    assert c.post("/api/auth/reset", json={"phone": "9870000002", "code": code, "password": "new-password"}).status_code == 200
    assert c.post("/api/auth/reset", json={"phone": "9870000002", "code": code, "password": "third-password"}).status_code == 400  # one use
    assert c.get("/api/auth/me", headers={"Authorization": f"Bearer {old}"}).status_code == 401  # old session ended
    assert c.post("/api/auth/login", json={"phone": "9870000002", "password": "new-password"}).json()["user"]["phone_verified"] is True


def test_phone_verification_flow(anon_client, http, monkeypatch):
    from app.services import ratelimit

    ratelimit.reset()
    c = anon_client
    t = c.post("/api/auth/register", json={"name": "Verify Me", "phone": "9870000003", "password": "a-password"}).json()["token"]
    h = {"Authorization": f"Bearer {t}"}
    assert c.post("/api/auth/verify/send").status_code == 401
    assert c.post("/api/auth/verify/send", headers=h).status_code == 503
    for k, v in {"twilio_api_base": http.url, "twilio_account_sid": "AC1", "twilio_auth_token": "t", "twilio_sms_from": "+14155550100",
                 "require_phone_verification": True}.items():
        monkeypatch.setattr(settings, k, v)
    http.code = 500
    assert c.post("/api/auth/verify/send", headers=h).status_code == 502  # the provider refused: never claim it was sent
    http.code = 200
    d = c.post("/api/intake/draft", json={"text": "Garbage not collected in Itwara, Nanded"}, headers=h).json()
    body = {"draft_id": d["draft_id"], "draft": d["draft"]}
    assert c.post("/api/intake/submit", json=body, headers=h).status_code == 403  # not verified yet
    assert c.post("/api/auth/verify/send", headers=h).json() == {"sent": True}
    code = parse_qs(http.got[-1][2].decode())["Body"][0].split(": ")[1][:6]
    assert c.post("/api/auth/verify", json={"code": "000000" if code != "000000" else "111111"}, headers=h).status_code == 400
    assert c.post("/api/auth/verify", json={"code": code}, headers=h).json()["phone_verified"] is True
    assert c.post("/api/intake/submit", json=body, headers=h).status_code == 201
