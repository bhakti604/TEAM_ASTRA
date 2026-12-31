"""Central settings. Every threshold the agents or policy use lives here, so it can be
tuned with environment variables (or backend/.env) instead of editing code."""
import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    app_name: str = "PRATISAAD"
    # A live server with real complaints. Render sets RENDER by itself; elsewhere set PRODUCTION=true. It switches off the
    # demonstration tools below, whatever their own settings say, and refuses to start with missing secrets (production_problems).
    production: bool = bool(os.environ.get("RENDER"))

    # SQLite by default (zero setup). Set DATABASE_URL to a Postgres URL for deployment.
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'pratisaad.db').as_posix()}"
    data_dir: Path = BACKEND_DIR / "data"
    auto_seed: bool = True  # seed from data_dir on startup when the DB is empty

    # LLM + embeddings. Provider "fake" is an offline, deterministic stand-in used by tests.
    google_api_key: str = ""
    llm_provider: str = "gemini"
    llm_model: str = "gemini-3.5-flash"
    llm_fallback_model: str = "gemini-3.5-flash-lite"
    llm_timeout_s: float = 25.0
    embedding_provider: str = "gemini"
    embedding_model: str = "gemini-embedding-001"
    embedding_dim: int = 768
    embedding_cache_dir: Path = BACKEND_DIR / "data" / "cache"

    # Langfuse tracing. Off automatically when keys are missing (and in tests).
    langfuse_enabled: bool = True
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_base_url: str = "https://cloud.langfuse.com"
    langfuse_public_traces: bool = False  # true = every trace viewable by link (demo / judging)

    # Classifier: confidence = llm_weight * llm_score + (1 - llm_weight) * knn_agree
    classifier_llm_weight: float = 0.60
    memory_top_k: int = 5
    # An alternate sensitive category scoring at least this much sends the case to a human.
    sensitive_alternate_threshold: float = 0.20

    # Policy gate
    confidence_threshold: float = 0.80

    # Duplicate agent (used from Phase 2)
    dup_likely_threshold: float = 0.80
    dup_suggest_threshold: float = 0.65
    dup_window_hours: int = 72
    # Is it the same incident? (services/similarity.py). Weights are renormalised over the factors that are known.
    group_weights: dict[str, float] = {"place": 0.30, "meaning": 0.20, "cause": 0.20, "time": 0.10, "category": 0.10, "photo": 0.10}
    group_high: float = 0.72       # with an exact place, one cause and no contradiction: grouped automatically
    group_medium: float = 0.50     # an officer is asked
    group_place_min: float = 0.85  # same landmark, or same village / area
    group_automatic: bool = True   # false = every group needs an officer
    scene_understanding: bool = True  # let Gemini (when configured) say what a photo of an ordinary complaint shows
    # Calibrated on gemini-embedding-001 (768-d), see README section 9:
    #   different issues (even same category/place): cosine 0.80-0.83 -> floor
    #   same issue, other language or paraphrase:    cosine 0.93-0.96 -> ceiling
    dup_cosine_floor: float = 0.82
    dup_cosine_ceiling: float = 0.93

    # SLA watcher (Phase 4)
    # None = use the threshold recommended by the model card (>=90% precision, <=30% flagged).
    sla_risk_threshold: float | None = None
    sla_elapsed_alert_ratio: float = 0.70
    sla_watcher_enabled: bool = True
    sla_watcher_interval_minutes: int = 5
    recurrence_min_count: int = 3          # this many SEPARATE problems (repaired in between) at one place ...
    demo_time_travel: bool = True          # allow POST /api/sla/run?as_of=... (demo / simulation only)
    sla_model_dir: Path = BACKEND_DIR / "app" / "ml"   # sla_model.joblib + sla_model_card.json
    demo_tamper_enabled: bool = True       # Sakshi Ledger demo may edit+restore an audit row; false in production

    # Department webhooks (services/webhooks.py). Empty = deliveries are SIMULATED and labelled so.
    webhook_urls: dict[str, str] = {}      # {"D003": "https://..."}
    webhook_url: str = ""                  # default for the others; may contain {department_id}
    webhook_secret: str = ""               # signs each POST (HMAC-SHA256)
    webhook_timeout_s: float = 5.0

    # Real message providers (services/providers.py). Empty = messages are SIMULATED and labelled so.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_starttls: bool = True
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_whatsapp_from: str = ""
    twilio_sms_from: str = ""
    twilio_api_base: str = "https://api.twilio.com"
    require_phone_verification: bool = False   # needs an SMS / WhatsApp provider

    upload_dir: Path = BACKEND_DIR / "uploads"  # complaint photos (git-ignored)

    backup_dir: Path | None = None              # a daily, checked copy of the SQLite database goes here (jobs/backup.py)
    backup_keep: int = 3

    # Dispute handling
    dispute_priority_boost: float = 1.20
    dispute_window_days: int = 30          # a resolution can be disputed this long after it was resolved/closed
    escalate_after_disputes: int = 2       # this many disputes on one case -> escalate to D020
    escalation_department_id: str = "D020"  # District Grievance Coordination Cell

    # Action agent
    action_llm_drafts: bool = True         # LLM drafts work-order text (template fallback)

    # Salt for the masked citizen reference ("Citizen #A7F3C1"). Change it in production.
    citizen_ref_salt: str = "pratisaad-demo-salt"

    # Encrypts who filed a confidential complaint. Empty = a key file outside the project on this computer
    # (services/vault.py). Set it on a server, and never change or lose it: old identities could not be opened.
    identity_key: str = ""

    # Request limits per signed-in user (or IP), to stop one client flooding the AI and the queue
    rate_limits_enabled: bool = True
    trust_proxy_headers: bool = False      # true behind Render/nginx: take the client IP from X-Forwarded-For

    cors_origins: str = "http://localhost:3000"
    # Optional extra: a shared secret also accepted on officer/admin endpoints (scripts, monitoring).
    # Officer/admin endpoints ALWAYS need a login now; an empty value only disables this extra secret.
    officer_access_token: str = ""

    # Logins. AUTH_SECRET signs session tokens: set a long random value in production (if empty, a random
    # one is made at start-up, so everyone is signed out on every restart).
    auth_secret: str = ""
    # The admin (officer) console login. The password is stored only as a hash:
    #   python -m app.services.passwords hash     (prints a hash to paste into ADMIN_PASSWORD_HASH)
    # If either is empty, nobody can sign in to the admin console.
    admin_username: str = ""
    admin_password_hash: str = ""
    citizen_session_hours: int = 720       # citizens stay signed in for 30 days
    officer_session_hours: int = 12        # admin sessions expire after a working day


def allowed_origins(setting: str) -> list[str]:
    """Browsers send the Origin without a trailing slash. localhost and 127.0.0.1 are the same computer, but not the same origin."""
    out = [o.strip().rstrip("/") for o in setting.split(",") if o.strip()]
    twin = [o.replace("//localhost", "//127.0.0.1") if "//localhost" in o else o.replace("//127.0.0.1", "//localhost") for o in out]
    return list(dict.fromkeys(out + twin))


def production_problems(s: Settings) -> list[str]:
    """What is wrong with the settings of a live server. Names only, never values."""
    out = []
    if len(s.auth_secret) < 32:
        out.append("AUTH_SECRET is missing or shorter than 32 characters")
    if len(s.identity_key) < 32:
        out.append("IDENTITY_KEY is missing or shorter than 32 characters")
    if s.citizen_ref_salt == Settings.model_fields["citizen_ref_salt"].default or len(s.citizen_ref_salt) < 16:
        out.append("CITIZEN_REF_SALT is missing, too short or still the public demo value")
    origins = [o.strip() for o in s.cors_origins.split(",") if o.strip()]
    if not origins or any(not o.startswith("https://") for o in origins):
        out.append("CORS_ORIGINS must list the https:// address of the website and nothing else")
    app_dir = BACKEND_DIR.as_posix() + "/"
    if s.database_url.startswith("sqlite") and s.database_url.split("///", 1)[-1].startswith(app_dir):
        out.append("DATABASE_URL points into the program folder, which every deployment replaces")
    if (s.upload_dir.as_posix() + "/").startswith(app_dir):
        out.append("UPLOAD_DIR points into the program folder, which every deployment replaces")
    return out


def storage_is_mounted(s: Settings) -> bool | None:
    """Is the SQLite file on a disk of its own? False = it disappears with the next deployment. None = another database."""
    if not s.database_url.startswith("sqlite"):
        return None
    folder = Path(s.database_url.split("///", 1)[-1]).parent
    return any(os.path.ismount(p) for p in (folder, *folder.parents) if p != p.parent)


settings = Settings()
if settings.production:
    settings.demo_time_travel = settings.demo_tamper_enabled = False
