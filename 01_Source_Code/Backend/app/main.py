import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import (audit, auth, catalog, desk, grievances, history, incidents_alerts, intake, live, mock_webhooks, officer, officers, photo_intake, photos, policy, privacy, recurring, security, showcase,
                     sla, speech, stats, tasks, workorders)
from app.config import allowed_origins, production_problems, settings, storage_is_mounted
from app.db.seed import is_seeded, seed_all
from app.db.session import SessionLocal, init_db
from app.services import live as live_updates
from app.services import providers
from app.services.area import OutsideArea
from app.services.tracing import flush as flush_traces


live_updates.install(SessionLocal)  # every commit is announced to the open dashboards


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.production:
        if problems := production_problems(settings):
            raise RuntimeError("Not started, please correct the settings of this server: " + "; ".join(problems))
        if storage_is_mounted(settings) is False:
            logging.getLogger("pratisaad").critical("No disk is attached to the database folder: all complaints disappear with the next deployment")
    init_db()
    if settings.auto_seed:
        with SessionLocal() as db:
            if not is_seeded(db):
                seed_all(db)
    scheduler = None
    if settings.sla_watcher_enabled:
        from apscheduler.schedulers.background import BackgroundScheduler

        from app.jobs.sla_watcher import scheduled_job

        scheduler = BackgroundScheduler(daemon=True)
        scheduler.add_job(scheduled_job, "interval", minutes=settings.sla_watcher_interval_minutes,
                          id="sla_watcher", max_instances=1, coalesce=True,
                          next_run_time=datetime.now() + timedelta(seconds=20))
        if settings.backup_dir:
            from app.jobs import backup

            # looks every 6 hours whether today's copy exists, so a restart does not skip a day
            scheduler.add_job(backup.scheduled_job, "interval", hours=6, id="backup", max_instances=1, coalesce=True, next_run_time=datetime.now() + timedelta(minutes=2))
        scheduler.start()
    yield
    if scheduler:
        scheduler.shutdown(wait=False)
    flush_traces()  # send any buffered Langfuse spans before the server stops


app = FastAPI(
    title="PRATISAAD API",
    description="Agentic grievance redressal for Nanded district (HackFusion 4.0). Mock backend + agents.",
    version="0.1.0",
    lifespan=lifespan,
)


class ReadableErrors:
    """An unexpected exception still gets a JSON answer from inside the CORS layer. Without this the browser sees no CORS header and
    reports the crash as a lost connection. The details go to the log, never to the caller."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        started = False

        async def watch(message):
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.inner(scope, receive, watch)
        except Exception:
            if scope["type"] != "http" or started:
                raise
            logging.getLogger("pratisaad").exception("Unhandled error in %s %s", scope["method"], scope["path"])
            await JSONResponse({"detail": {"code": "server_error", "message": "Something went wrong on the server"}}, status_code=500)(scope, receive, send)


app.add_middleware(ReadableErrors)  # added first = inside CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins(settings.cors_origins),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(OutsideArea)
async def outside_area(_, e: OutsideArea):
    """The same structured answer from every way in: not a lost connection, and nothing to send again."""
    return JSONResponse({"detail": e.detail}, status_code=422)


for r in (auth, catalog, history, speech, intake, grievances, photo_intake, photos, policy, privacy, tasks, desk, recurring, officer, officers, workorders, mock_webhooks, audit, incidents_alerts,
          sla, stats, security, showcase, live):
    app.include_router(r.router)


@app.get("/api/health", tags=["meta"])
def health():
    from app.agents import dialogue
    from app.services import visual_intake
    from app.services.llm import ai_mode, voice_available

    ai = ai_mode()
    # gemini: the model is used. degraded: a key is set, but the latest message had to be answered by the rules. offline_rules: no key.
    mode = "offline_rules" if ai.startswith("offline") else "degraded" if dialogue.LAST.get("failure") else "gemini"
    return {"status": "ok", "app": settings.app_name, "mode": mode, "ai": ai, "ai_last_message": dialogue.LAST or None, "voice": voice_available(), "photo_understanding": visual_intake.available(), "providers": providers.status(),
            "demo": {"time_travel": settings.demo_time_travel, "tamper": settings.demo_tamper_enabled}, "production": settings.production,
            **({"disk_attached": storage_is_mounted(settings)} if settings.production else {}),
            "admin_login_configured": bool(settings.admin_username and settings.admin_password_hash)}
