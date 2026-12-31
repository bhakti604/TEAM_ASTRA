"""Browser tests. They start their own backend (temporary database, offline AI, port 8010 by default) and serve the production
frontend build (port 3010), so they never touch your data or a running dev server.

    cd frontend && npm run build
    cd .. && backend/.venv/Scripts/python -m pytest e2e -q        (first time: python -m playwright install chromium)
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]  # 01_Source_Code (holds Backend and Frontend)
sys.path.insert(0, str(ROOT / "Backend"))
from app.services.passwords import hash_password  # noqa: E402

PORT = int(os.environ.get("E2E_PORT", "8010"))  # set another value to run two groups at the same time
API, WEB = f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT - 5000}"
ADMIN, PASSWORD, SERVICE = "e2e-admin", "e2e-only-password", "e2e-service-token"


def _wait(url, proc, name):
    for _ in range(120):
        if proc.poll() is not None:
            raise RuntimeError(f"{name} stopped with code {proc.returncode}")
        try:
            urllib.request.urlopen(url, timeout=2)
            return
        except OSError:
            time.sleep(0.5)
    raise RuntimeError(f"{name} did not start")


# One server and one database per test file: a complaint or a policy version from another file changes what the app rightly answers.
@pytest.fixture(scope="module")
def servers(request):
    tmp = Path(tempfile.mkdtemp(prefix="pratisaad-e2e-"))
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{(tmp / 'e2e.db').as_posix()}", "GOOGLE_API_KEY": "", "LLM_PROVIDER": "gemini",
           "EMBEDDING_PROVIDER": "gemini", "LANGFUSE_ENABLED": "false", "SLA_WATCHER_ENABLED": "false", "UPLOAD_DIR": str(tmp / "up"),
           "CORS_ORIGINS": WEB, "AUTH_SECRET": "e2e", "IDENTITY_KEY": "e2e-identity-key", "ADMIN_USERNAME": ADMIN, "ADMIN_PASSWORD_HASH": hash_password(PASSWORD),
           "OFFICER_ACCESS_TOKEN": SERVICE, "RATE_LIMITS_ENABLED": "false", "SMTP_HOST": "", "TWILIO_ACCOUNT_SID": "", "WEBHOOK_URL": "",
           "WEBHOOK_URLS": "{}", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(Path(__file__).resolve().parent)}
    def start_api():
        return subprocess.Popen([sys.executable, "-m", "uvicorn", getattr(request.module, "SERVER", "app.main:app"), "--port", str(PORT), "--log-level", "warning"], cwd=ROOT / "Backend", env=env)

    api = start_api()

    class Control:
        """Stops and starts the backend, for the reconnection test."""

        def stop(self):
            api.terminate()
            api.wait(10)

        def start(self):
            nonlocal api
            api = start_api()
            _wait(API + "/api/health", api, "Backend")

    nxt = ROOT / "Frontend" / "node_modules" / "next" / "dist" / "bin" / "next"
    web = subprocess.Popen([shutil.which("node") or "node", str(nxt), "start", "-p", str(PORT - 5000)], cwd=ROOT / "Frontend", stdout=subprocess.DEVNULL)
    try:
        _wait(API + "/api/health", api, "Backend")
        _wait(WEB, web, "frontend (run `npm run build` first)")
        yield Control()
    finally:
        for p in (web, api):
            p.terminate()
            p.wait(10)
        shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope="module")
def browser(servers):
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def person(browser):
    """person() opens a separate browser profile (one per citizen / officer). Fails the test on any page error."""
    ctxs, errors = [], []

    def new(lang="en", mobile=False, init=None, app=False):
        c = browser.new_context(viewport={"width": 390, "height": 844} if mobile else {"width": 1366, "height": 900},
                                service_workers="allow" if app else "block")  # a worker would hide requests from route()
        c.set_default_timeout(15000)
        c.add_init_script(f"if (!localStorage.getItem('pratisaad.lang')) localStorage.setItem('pratisaad.lang', '{lang}')")
        # route() below does not cover WebSockets
        c.add_init_script(f"""window.WebSocket = class extends window.WebSocket {{
            constructor(url, p) {{ super(String(url).replace(':8000/', ':{PORT}/'), p); }} }}""")
        if init:
            c.add_init_script(init)
        # the build points at :8000; send those calls to the test backend instead
        c.route(re.compile(r"^http://localhost:8000/"), lambda r: r.continue_(url=r.request.url.replace(":8000", f":{PORT}")))
        c.route(re.compile(r"^https://www\.google\.com/"), lambda r: r.fulfill(status=200, content_type="text/html", body="<title>weather</title>"))  # where "Leave quickly" goes
        page = c.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        ctxs.append(c)
        return page

    yield new
    for c in ctxs:
        c.close()
    assert not errors, errors


