"""Database tables. Categories and departments are loaded from the organisers' CSVs and are
the source of truth for SLA days and policy flags: nothing about them is hard-coded."""
from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.utils import utcnow


class Department(Base):
    __tablename__ = "departments"
    department_id: Mapped[str] = mapped_column(String(8), primary_key=True)
    department_name: Mapped[str] = mapped_column(String(120))
    service_scope: Mapped[str] = mapped_column(Text, default="")
    jurisdiction_type: Mapped[str] = mapped_column(String(60), default="")
    jurisdiction_talukas: Mapped[list] = mapped_column(JSON, default=list)
    contact_email_demo: Mapped[str] = mapped_column(String(120), default="")
    contact_channel: Mapped[str] = mapped_column(String(120), default="")
    mock_webhook_id: Mapped[str] = mapped_column(String(40), unique=True)
    is_real_contact: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")


class Category(Base):
    __tablename__ = "categories"
    category_id: Mapped[str] = mapped_column(String(8), primary_key=True)
    category: Mapped[str] = mapped_column(String(120))
    subcategory: Mapped[str] = mapped_column(String(160))
    responsible_department_id: Mapped[str] = mapped_column(ForeignKey("departments.department_id"))
    responsible_department: Mapped[str] = mapped_column(String(120))
    default_assignee: Mapped[str] = mapped_column(String(160))
    sla_days: Mapped[int] = mapped_column(Integer)
    sensitive: Mapped[bool] = mapped_column(Boolean)
    identity_hiding: Mapped[bool] = mapped_column(Boolean)
    default_priority: Mapped[str] = mapped_column(String(10))
    auto_resolution_allowed: Mapped[bool] = mapped_column(Boolean)
    policy_note: Mapped[str] = mapped_column(Text, default="")


class HistoryCase(Base):
    """The 800 synthetic past grievances. Used as evidence (case memory) and for SLA stats."""

    __tablename__ = "history_cases"
    grievance_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    complaint_text: Mapped[str] = mapped_column(Text)
    category_id: Mapped[str] = mapped_column(ForeignKey("categories.category_id"))
    department_id: Mapped[str] = mapped_column(ForeignKey("departments.department_id"))
    taluka: Mapped[str] = mapped_column(String(60))
    locality: Mapped[str] = mapped_column(String(80))
    submission_date: Mapped[date] = mapped_column(Date)
    resolution_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20))
    resolution_text: Mapped[str] = mapped_column(Text, default="")
    citizen_feedback: Mapped[str] = mapped_column(String(40), default="")
    priority: Mapped[str] = mapped_column(String(10))
    sla_days: Mapped[int] = mapped_column(Integer)
    sensitive: Mapped[bool] = mapped_column(Boolean)
    identity_hiding: Mapped[bool] = mapped_column(Boolean)
    resolution_actor: Mapped[str] = mapped_column(String(20))
    ai_auto_closed: Mapped[bool] = mapped_column(Boolean)
    # Derived at seed time
    days_taken: Mapped[int | None] = mapped_column(Integer, nullable=True)
    breached_sla: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # Filled by the embedding step (Phase 2)
    embedding: Mapped[list | None] = mapped_column(JSON, nullable=True)


class Incident(Base):
    """A group of grievances about the same real-world problem. Members keep their own IDs."""

    __tablename__ = "incidents"
    id: Mapped[str] = mapped_column(String(16), primary_key=True)  # INC-0001
    category_id: Mapped[str] = mapped_column(ForeignKey("categories.category_id"))
    taluka: Mapped[str] = mapped_column(String(60))
    locality: Mapped[str | None] = mapped_column(String(80), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="OPEN")  # OPEN/CONFIRMED/SPLIT/RESOLVED
    confirmed_by_officer: Mapped[bool] = mapped_column(Boolean, default=False)
    member_count: Mapped[int] = mapped_column(Integer, default=0)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)  # one sentence for the whole group (services/similarity.common)
    root_cause: Mapped[str | None] = mapped_column(Text, nullable=True)  # only when a citizen's words establish it
    actions: Mapped[list | None] = mapped_column(JSON, nullable=True)  # everything that has to be done, from all members and officers
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)  # why these belong together
    recurs_from: Mapped[str | None] = mapped_column(String(20), nullable=True)  # an earlier, finished complaint about the same thing
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Grievance(Base):
    __tablename__ = "grievances"
    id: Mapped[str] = mapped_column(String(20), primary_key=True)  # GRV-2026-00001
    citizen_ref: Mapped[str] = mapped_column(String(24))  # masked, e.g. "Citizen #A7F3C1"
    contact: Mapped[str | None] = mapped_column(String(120), nullable=True)  # never returned by the API
    # The signed-in citizen who filed it (None for simulator/officer-created and pre-login cases).
    # Only that citizen can track, confirm or dispute it. Never returned by the officer API.
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    channel: Mapped[str] = mapped_column(String(16), default="web")  # web/voice/whatsapp/ivr
    language: Mapped[str] = mapped_column(String(8), default="auto")
    raw_text: Mapped[str] = mapped_column(Text)  # PII-masked before storage
    audio_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    image_before: Mapped[str | None] = mapped_column(String(300), nullable=True)
    image_after: Mapped[str | None] = mapped_column(String(300), nullable=True)

    description: Mapped[str | None] = mapped_column(Text, nullable=True)  # English summary
    category_id: Mapped[str | None] = mapped_column(ForeignKey("categories.category_id"), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    taluka: Mapped[str | None] = mapped_column(String(60), nullable=True)
    locality: Mapped[str | None] = mapped_column(String(80), nullable=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    place_source: Mapped[str | None] = mapped_column(String(8), nullable=True)  # MANUAL / GPS / PHOTO; the position itself is in case_locations

    urgency: Mapped[str] = mapped_column(String(10), default="medium")
    priority_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    priority_breakdown: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    sentiment: Mapped[str | None] = mapped_column(String(20), nullable=True)

    status: Mapped[str] = mapped_column(String(20), default="SUBMITTED")
    assigned_dept: Mapped[str | None] = mapped_column(ForeignKey("departments.department_id"), nullable=True)
    assignee: Mapped[str | None] = mapped_column(String(160), nullable=True)
    assigned_officer: Mapped[str | None] = mapped_column(String(60), nullable=True, index=True)  # officers.username
    incident_id: Mapped[str | None] = mapped_column(ForeignKey("incidents.id"), nullable=True)

    due_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    breach_risk: Mapped[float | None] = mapped_column(Float, nullable=True)

    gate_decision: Mapped[str | None] = mapped_column(String(16), nullable=True)  # AUTO_ROUTE/HUMAN_REVIEW
    gate_rule: Mapped[str | None] = mapped_column(String(40), nullable=True)
    gate_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    resolution_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolution_actor: Mapped[str | None] = mapped_column(String(20), nullable=True)
    citizen_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    dispute_count: Mapped[int] = mapped_column(Integer, default=0)

    # True when the complaint itself looked sensitive although its category is ordinary (see services/privacy.py)
    sensitive_signal: Mapped[bool | None] = mapped_column(Boolean, nullable=True, default=False)
    # Phase 2: what the agents found, kept for the "Why?" card
    ai_details: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    duplicate_suggestions: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # a complaint that started with a photo: what the image model saw, what the citizen said about it, corrections by officers
    visual: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    embedding: Mapped[list | None] = mapped_column(JSON, nullable=True)

    trace_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Live policy (services/policy.py): which version last decided this case, and what it says
    policy_version: Mapped[str | None] = mapped_column(String(12), nullable=True)
    policy_dept: Mapped[str | None] = mapped_column(String(8), nullable=True, index=True)
    answers: Mapped[dict | None] = mapped_column(JSON, nullable=True)          # {field_id: value}
    pending_fields: Mapped[list | None] = mapped_column(JSON, nullable=True)   # [{field_id, problem}]
    # One submission = one grievance, however often the client retries
    submission_key: Mapped[str | None] = mapped_column(String(80), nullable=True)
    # Escalation (services/escalation.py): 0 duty officer, 1 supervisor, 2 senior officer
    escalation_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    escalation_due_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    needs_intervention: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # Result of the before/after evidence check (services/evidence.py)
    evidence: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Privacy (services/privacy.py): empty = NORMAL, CONFIDENTIAL (who filed it is only in protected_identities), ANONYMOUS (nobody knows)
    privacy_mode: Mapped[str | None] = mapped_column(String(12), nullable=True, index=True)
    privacy_topics: Mapped[list | None] = mapped_column(JSON, nullable=True)  # why it was protected: harassment, corruption ...

    __table_args__ = (Index("uq_grievance_submission_key", "submission_key", unique=True),)


class StatusHistory(Base):
    """Per-grievance update trail. Every grievance gets its own, even inside an incident."""

    __tablename__ = "status_history"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[str] = mapped_column(ForeignKey("grievances.id"), index=True)
    old_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    new_status: Mapped[str] = mapped_column(String(20))
    actor: Mapped[str] = mapped_column(String(20))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class WorkOrder(Base):
    __tablename__ = "work_orders"
    id: Mapped[str] = mapped_column(String(16), primary_key=True)  # WO-00001
    grievance_id: Mapped[str] = mapped_column(ForeignKey("grievances.id"), index=True)
    department_id: Mapped[str] = mapped_column(ForeignKey("departments.department_id"))
    webhook_id: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict] = mapped_column(JSON)
    response: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="CREATED")  # CREATED/SENT/SEND_FAILED/ACCEPTED/COMPLETED/FAILED
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    # Phase 3: AI-drafted work order + the department's report back
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    estimated_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    drafted_by: Mapped[str | None] = mapped_column(String(60), nullable=True)  # model name or "template"
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completion_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_by: Mapped[str | None] = mapped_column(String(60), nullable=True)  # officer, or the department callback


class Notification(Base):
    """Every message sent to a citizen (or a department duty officer). Doubles as the outbox.
    Recipient is stored masked; message bodies never contain personal data."""

    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[str] = mapped_column(ForeignKey("grievances.id"), index=True)
    event: Mapped[str] = mapped_column(String(30))       # registered_auto / resolved / reopened / ...
    channel: Mapped[str] = mapped_column(String(16))     # in_app / email / whatsapp
    language: Mapped[str] = mapped_column(String(8))
    message: Mapped[str] = mapped_column(Text)
    recipient_masked: Mapped[str | None] = mapped_column(String(80), nullable=True)
    provider: Mapped[str] = mapped_column(String(30))    # in-app / smtp / twilio-whatsapp / none
    status: Mapped[str] = mapped_column(String(12))      # SENT / SIMULATED / FAILED
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class WebhookEvent(Base):
    """What the mock department webhooks received. Stands in for real department systems."""

    __tablename__ = "webhook_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    webhook_id: Mapped[str] = mapped_column(String(40), index=True)
    payload: Mapped[dict] = mapped_column(JSON)
    received_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    # SIMULATED (no URL configured) / PENDING / DELIVERED / FAILED
    status: Mapped[str | None] = mapped_column(String(12), nullable=True, index=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(String(80), nullable=True)
    attempts: Mapped[int | None] = mapped_column(Integer, nullable=True)


class Alert(Base):
    __tablename__ = "alerts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # SLA_RISK / SLA_BREACH / RECURRING / DISPUTE / ESCALATION / VERIFY_RESOLUTION / WORK_ORDER_FAILED
    type: Mapped[str] = mapped_column(String(20))
    grievance_id: Mapped[str | None] = mapped_column(ForeignKey("grievances.id"), nullable=True)
    incident_id: Mapped[str | None] = mapped_column(ForeignKey("incidents.id"), nullable=True)
    risk: Mapped[float | None] = mapped_column(Float, nullable=True)
    message: Mapped[str] = mapped_column(Text)
    key: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)  # dedupe key
    explanation: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    acknowledged: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AuditLog(Base):
    """Hash-chained audit trail ("Sakshi Ledger"). hash = sha256(prev_hash + entry)."""

    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor: Mapped[str] = mapped_column(String(20))  # AI_SYSTEM/HUMAN_OFFICER/CITIZEN/SYSTEM
    agent: Mapped[str | None] = mapped_column(String(40), nullable=True)
    model: Mapped[str | None] = mapped_column(String(60), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    tool: Mapped[str | None] = mapped_column(String(40), nullable=True)
    record_id: Mapped[str | None] = mapped_column(String(24), nullable=True, index=True)
    policy_rule: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[str] = mapped_column(Text)
    outcome: Mapped[str] = mapped_column(String(10), default="OK")  # OK/BLOCKED/ERROR
    trace_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    timestamp: Mapped[str] = mapped_column(String(32))  # ISO string so the hash is stable
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))


class SecurityEvent(Base):
    """One attempt to make the system do something it must not do, and what was decided. Append-only: database triggers refuse
    UPDATE and DELETE (db/session.py), and the matching audit row carries the event id inside the hash chain."""

    __tablename__ = "security_events"
    id: Mapped[str] = mapped_column(String(20), primary_key=True)  # SEC-1a2b3c4d5e
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    grievance_id: Mapped[str | None] = mapped_column(String(24), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(30))  # INSTRUCTION_IN_TEXT / UNAUTHORIZED_ACTION / ACCESS_DENIED / ROLE_SPOOF / AI_OUTPUT
    category: Mapped[str] = mapped_column(String(30))  # see services/injection.py
    severity: Mapped[str] = mapped_column(String(10))  # medium / high / critical
    actor: Mapped[str] = mapped_column(String(20))  # CITIZEN / OFFICER / ADMIN / AI_SYSTEM / SYSTEM / ANONYMOUS
    actor_ref: Mapped[str | None] = mapped_column(String(60), nullable=True)  # masked citizen reference, officer username or agent name
    action: Mapped[str] = mapped_column(String(80))
    allowed: Mapped[bool] = mapped_column(Boolean, default=False)
    reason: Mapped[str] = mapped_column(Text)
    source: Mapped[str | None] = mapped_column(String(40), nullable=True)
    excerpt: Mapped[str | None] = mapped_column(String(240), nullable=True)  # personal data masked
    policy_version: Mapped[str | None] = mapped_column(String(10), nullable=True)
    model: Mapped[str | None] = mapped_column(String(60), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    trace_id: Mapped[str | None] = mapped_column(String(64), nullable=True)


class SecurityReview(Base):
    """An officer looked at an event. Append-only too: a later opinion is a new row."""

    __tablename__ = "security_reviews"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(ForeignKey("security_events.id"), index=True)
    verdict: Mapped[str] = mapped_column(String(12))  # CONFIRMED / FALSE_ALARM
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    by: Mapped[str] = mapped_column(String(60))
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class DemoTamper(Base):
    """Original text of an audit row edited by the Sakshi Ledger demo, so it can always be restored."""

    __tablename__ = "demo_tamper"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    audit_id: Mapped[int] = mapped_column(Integer, unique=True)
    original_summary: Mapped[str] = mapped_column(Text)


class OfficerCorrection(Base):
    """Officer category fixes. Fed back to the classifier as examples (learning loop)."""

    __tablename__ = "officer_corrections"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[str] = mapped_column(ForeignKey("grievances.id"))
    old_category: Mapped[str | None] = mapped_column(String(8), nullable=True)
    new_category: Mapped[str] = mapped_column(String(8))
    officer: Mapped[str] = mapped_column(String(60))
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class User(Base):
    """A citizen account (mobile number + password). Admin/officer logins are NOT stored here: the admin
    console uses the ADMIN_USERNAME / ADMIN_PASSWORD_HASH credentials from the server environment."""

    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(80))
    phone: Mapped[str] = mapped_column(String(15), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    phone_verified: Mapped[bool | None] = mapped_column(Boolean, nullable=True, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Officer(Base):
    """An individual officer account, created by an administrator. Department and talukas limit what they see."""

    __tablename__ = "officers"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(60), unique=True, index=True)
    email: Mapped[str | None] = mapped_column(String(120), nullable=True)  # optional second way to sign in, lower case
    name: Mapped[str] = mapped_column(String(80))
    role: Mapped[str] = mapped_column(String(10), default="OFFICER")  # OFFICER / ADMIN
    department_id: Mapped[str | None] = mapped_column(ForeignKey("departments.department_id"), nullable=True)
    talukas: Mapped[list] = mapped_column(JSON, default=list)  # empty = the whole department area
    password_hash: Mapped[str] = mapped_column(String(200))
    level: Mapped[str | None] = mapped_column(String(12), nullable=True)  # DUTY / SUPERVISOR / SENIOR
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    # May open a protected identity, with a written reason, in a case they lead. Never automatic, not even for administrators.
    can_view_identity: Mapped[bool | None] = mapped_column(Boolean, nullable=True, default=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class PhoneCode(Base):
    """A one-time code sent to a mobile number (stored only as a hash)."""

    __tablename__ = "phone_codes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    phone: Mapped[str] = mapped_column(String(15), index=True)
    purpose: Mapped[str] = mapped_column(String(10))  # reset / verify
    code_hash: Mapped[str] = mapped_column(String(200))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class Photo(Base):
    """A complaint photo. The file name is random; the image is re-encoded, so location metadata is gone."""

    __tablename__ = "photos"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    grievance_id: Mapped[str | None] = mapped_column(ForeignKey("grievances.id"), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(8), default="before")  # before (citizen) / after (officer)
    uploaded_by: Mapped[str] = mapped_column(String(60))
    size: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    # Read from the file BEFORE the metadata is removed. Used only to compare evidence; never shown as coordinates.
    taken_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    phash: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    sharpness: Mapped[float | None] = mapped_column(Float, nullable=True)
    brightness: Mapped[float | None] = mapped_column(Float, nullable=True)
    accuracy_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    task_id: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)  # evidence for one department's task
    scene: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # what an image model saw, from a fixed list; None = not looked at


class CaseLocation(Base):
    """A position that a citizen confirmed as the place of the problem, or where an officer checked it. Optional; see services/place.py."""

    __tablename__ = "case_locations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[str] = mapped_column(ForeignKey("grievances.id"), index=True)
    source: Mapped[str] = mapped_column(String(8))  # GPS / PHOTO (citizen) / OFFICER
    lat: Mapped[float] = mapped_column(Float)
    lng: Mapped[float] = mapped_column(Float)
    accuracy_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # when the device measured it
    by: Mapped[str] = mapped_column(String(60))
    differs: Mapped[bool] = mapped_column(Boolean, default=False)  # nearer to another taluka than the written one
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class CaseRelation(Base):
    """What an officer (or the system, for RECURS) decided about two complaints. The pair is stored in both directions of reading: a < b."""

    __tablename__ = "case_relations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    a: Mapped[str] = mapped_column(ForeignKey("grievances.id"), index=True)
    b: Mapped[str] = mapped_column(ForeignKey("grievances.id"), index=True)
    kind: Mapped[str] = mapped_column(String(12))  # GROUPED / SEPARATE / RELATED / INFO_ASKED / RECURS
    note: Mapped[str] = mapped_column(Text, default="")
    by: Mapped[str] = mapped_column(String(60))
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Support(Base):
    """A citizen who added information to a problem that was already reported, instead of registering it again. They can follow its
    progress; they never see the complaint or who filed it."""

    __tablename__ = "supports"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[str] = mapped_column(ForeignKey("grievances.id"), index=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    text: Mapped[str] = mapped_column(Text)  # personal data masked
    source: Mapped[str | None] = mapped_column(String(40), nullable=True, unique=True)  # the draft it came from: a repeated request adds nothing
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# ---------- problem-statement extensions ----------

class PolicyVersion(Base):
    """One row per policy import that was activated or refused. The active snapshot is the row with status ACTIVE."""

    __tablename__ = "policy_versions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[str] = mapped_column(String(12), index=True)
    status: Mapped[str] = mapped_column(String(12), index=True)  # ACTIVE / SUPERSEDED / REJECTED
    checksum: Mapped[str] = mapped_column(String(64))
    snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # the four files as rows (None when refused)
    errors: Mapped[list | None] = mapped_column(JSON, nullable=True)
    report: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    actor: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class CaseEvent(Base):
    """What happened to a case because of a policy change, deadline, reminder or escalation. `key` is unique, so one
    trigger can never be processed twice. `effects_done` is an outbox flag: messages are sent after the commit."""

    __tablename__ = "case_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[str] = mapped_column(ForeignKey("grievances.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # POLICY / ANSWERS / ESCALATION / INTERVENTION / REMINDER / NO_REPLY
    key: Mapped[str] = mapped_column(String(160), unique=True)
    message: Mapped[str] = mapped_column(Text)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    effects_done: Mapped[bool] = mapped_column(Boolean, default=True)


class CaseTask(Base):
    """One department's part of a grievance."""

    __tablename__ = "case_tasks"
    id: Mapped[str] = mapped_column(String(16), primary_key=True)  # TSK-00001
    grievance_id: Mapped[str] = mapped_column(ForeignKey("grievances.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    department_id: Mapped[str] = mapped_column(ForeignKey("departments.department_id"), index=True)
    owner: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(12), default="READY")  # WAITING / READY / IN_PROGRESS / DONE / CANCELLED
    depends_on: Mapped[list] = mapped_column(JSON, default=list)
    mandatory: Mapped[bool] = mapped_column(Boolean, default=True)
    due_at: Mapped[datetime] = mapped_column(DateTime)
    progress: Mapped[int] = mapped_column(Integer, default=0)  # goes up only when real progress is recorded
    progress_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    loop_stopped: Mapped[bool] = mapped_column(Boolean, default=False)  # only a senior officer may move it now
    assigned_officer: Mapped[str | None] = mapped_column(String(60), nullable=True)  # account name; empty when no account covers the area
    created_by: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=utcnow, onupdate=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)  # what this department needs to know, never the citizen's words
    priority: Mapped[str | None] = mapped_column(String(10), nullable=True)  # LOW / MEDIUM / HIGH / CRITICAL
    safety: Mapped[bool | None] = mapped_column(Boolean, nullable=True, default=False)  # needs a safety clearance and a supervisor's check
    verification: Mapped[str | None] = mapped_column(String(10), nullable=True)  # PENDING / VERIFIED / REJECTED
    verified_by: Mapped[str | None] = mapped_column(String(60), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_by: Mapped[str | None] = mapped_column(String(60), nullable=True)
    escalation_level: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 1 supervisor, 2 senior officer
    escalation_due_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class TaskUpdate(Base):
    """Everything that happened to a department's task, in order. Append-only."""

    __tablename__ = "task_updates"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[str] = mapped_column(ForeignKey("case_tasks.id"), index=True)
    grievance_id: Mapped[str] = mapped_column(String(20), index=True)
    # CREATED / STARTED / PROGRESS / DONE / CANCELLED / REASSIGNED / CLARIFICATION / ASSISTANCE / VERIFIED / REJECTED / ESCALATED / TRANSFER / READY / EVIDENCE
    kind: Mapped[str] = mapped_column(String(16))
    note: Mapped[str] = mapped_column(Text, default="")
    by: Mapped[str] = mapped_column(String(60))
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ProtectedIdentity(Base):
    """Who filed a confidential complaint, kept apart from the complaint and encrypted (services/vault.py)."""

    __tablename__ = "protected_identities"
    grievance_id: Mapped[str] = mapped_column(ForeignKey("grievances.id"), primary_key=True)
    owner_key: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)  # keyed hash of the account, so the citizen finds their own case
    sealed: Mapped[str] = mapped_column(Text)  # encrypted: name, phone, contact, the words as written
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class IdentityAccess(Base):
    """Each time somebody opened a protected identity, and why. Append-only."""

    __tablename__ = "identity_access"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[str] = mapped_column(ForeignKey("grievances.id"), index=True)
    officer: Mapped[str] = mapped_column(String(60))
    purpose: Mapped[str] = mapped_column(String(30))
    reason: Mapped[str] = mapped_column(String(500))
    what: Mapped[str] = mapped_column(String(20))  # IDENTITY / PHOTO
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AnonymousAccess(Base):
    """The private code of one anonymous complaint, only as a hash. There is no account, phone number or address here."""

    __tablename__ = "anonymous_access"
    verifier: Mapped[str] = mapped_column(String(64), primary_key=True)
    grievance_id: Mapped[str | None] = mapped_column(ForeignKey("grievances.id"), nullable=True, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class CaseMessage(Base):
    """What the citizen wrote to the officers about a filed complaint. Officers answer with a notification (services/notify.py)."""

    __tablename__ = "case_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[str] = mapped_column(ForeignKey("grievances.id"), index=True)
    text: Mapped[str] = mapped_column(Text)  # personal data masked
    seen_by: Mapped[str | None] = mapped_column(String(60), nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class TaskTransfer(Base):
    """Every hand-off of a task, including the one that was stopped."""

    __tablename__ = "task_transfers"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[str] = mapped_column(ForeignKey("case_tasks.id"), index=True)
    from_dept: Mapped[str] = mapped_column(String(8))
    to_dept: Mapped[str] = mapped_column(String(8))
    reason: Mapped[str] = mapped_column(Text)
    by: Mapped[str] = mapped_column(String(60))
    progress: Mapped[int] = mapped_column(Integer)  # the task's progress counter at that moment
    outcome: Mapped[str] = mapped_column(String(10), default="MOVED")  # MOVED / STOPPED / DECIDED (by a senior officer)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class SavedDraft(Base):
    """An unfinished complaint, kept on the server so the citizen can resume it on any device."""

    __tablename__ = "saved_drafts"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    data: Mapped[dict] = mapped_column(JSON)  # masked text, draft, safety signals, trace id; encrypted when private
    # Private drafts: user_id is 0 and this is the hash of the private code, or the keyed hash of the account
    owner_key: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    urgent: Mapped[bool] = mapped_column(Boolean, default=False)
    grievance_id: Mapped[str | None] = mapped_column(String(20), nullable=True)  # set once submitted
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    flagged_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class PhotoReading(Base):
    """What the image model said about a photo that starts a complaint. The photo itself is NOT here: it stays on the citizen's phone until
    the complaint is registered. Deleted after 24 hours, or as soon as the complaint is registered."""

    __tablename__ = "photo_readings"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    owner: Mapped[int] = mapped_column(Integer, index=True)
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class DraftEvent(Base):
    """What happened to a complaint before and while it was registered: saved, reminded, submitted, sent again. Never its words.
    It outlives the draft, whose text is deleted after 30 days."""

    __tablename__ = "draft_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    draft_id: Mapped[str] = mapped_column(String(40), index=True)
    grievance_id: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)  # set once submitted
    kind: Mapped[str] = mapped_column(String(20))  # DRAFT_SAVED / DRAFT_EDITED / DRAFT_RESUMED / NOT_COMPLETE / SUBMITTED / RETRY / RECOVERED / DRAFT_REMINDER / DRAFT_FLAGGED / DISCARDED
    note: Mapped[str] = mapped_column(String(200), default="")
    times: Mapped[int] = mapped_column(Integer, default=1)  # the same thing several times in a row is one line
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Inspection(Base):
    """A preventive inspection proposed from a recurring pattern. An officer approves or rejects it."""

    __tablename__ = "inspections"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    pattern_key: Mapped[str] = mapped_column(String(160), unique=True)
    department_id: Mapped[str] = mapped_column(String(8))
    taluka: Mapped[str] = mapped_column(String(60))
    locality: Mapped[str] = mapped_column(String(80))
    hypothesis: Mapped[str] = mapped_column(Text)
    case_ids: Mapped[list] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(12), default="APPROVED")  # APPROVED / REJECTED / DONE
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    finding: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_by: Mapped[str] = mapped_column(String(60))
    due_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
