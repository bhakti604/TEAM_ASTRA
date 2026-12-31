"""Live updates for open dashboards.

A database session notes which complaints it changed; the note is published only after the COMMIT succeeded (a rollback throws it
away), whatever code made the change. A note holds ids and topics, never complaint text. What a connection hears about is decided
per person with the same scope() rule as every other endpoint (app/api/live.py), and the page then loads the data through the
normal, permission-checked API.

One process, like the rest of the app. Pages also reload now and then, so a change made by another process still arrives."""
import asyncio
import logging
import threading
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import event

from app.db import models as m
from app.utils import utcnow

log = logging.getLogger(__name__)

TOPICS = {m.Grievance: "grievances", m.StatusHistory: "grievances", m.CaseEvent: "grievances", m.Incident: "incidents", m.Alert: "alerts", m.WorkOrder: "work_orders",
          m.CaseTask: "tasks", m.Notification: "messages", m.Photo: "photos", m.CaseLocation: "photos", m.SecurityEvent: "security", m.SecurityReview: "security", m.PolicyVersion: "policy",
          m.TaskUpdate: "tasks", m.TaskTransfer: "tasks", m.CaseMessage: "messages", m.IdentityAccess: "messages", m.Support: "messages", m.CaseRelation: "incidents"}
QUEUE = 500


@dataclass(frozen=True)
class Change:
    at: datetime
    topics: frozenset[str]
    ids: frozenset[str] = frozenset()  # complaints
    incidents: frozenset[str] = frozenset()


class Subscriber:
    """The inbox of one connection. Commits happen in worker threads, the connection lives in the event loop."""

    def __init__(self, account: str):
        self.account = account
        self.loop = asyncio.get_running_loop()
        self.inbox: asyncio.Queue = asyncio.Queue(QUEUE)
        self.overflow = False  # too slow: the page is told to load everything again

    def _put(self, c: Change) -> None:
        try:
            self.inbox.put_nowait(c)
        except asyncio.QueueFull:
            self.overflow = True

    def push(self, c: Change) -> None:
        try:
            self.loop.call_soon_threadsafe(self._put, c)
        except RuntimeError:  # the loop is closing
            pass


_subs: set[Subscriber] = set()
_lock = threading.Lock()
MAX_PER_ACCOUNT, MAX_TOTAL = 20, 1000


def join(account: str) -> Subscriber | None:
    s = Subscriber(account)
    with _lock:
        if len(_subs) >= MAX_TOTAL or sum(x.account == account for x in _subs) >= MAX_PER_ACCOUNT:
            return None
        _subs.add(s)
    return s


def leave(s: Subscriber) -> None:
    with _lock:
        _subs.discard(s)


def connections() -> int:
    with _lock:
        return len(_subs)


def publish(c: Change) -> None:
    with _lock:
        subs = list(_subs)
    for s in subs:
        s.push(c)


def _note(session, _ctx) -> None:
    try:
        topics, ids, incidents = session.info.setdefault("live", (set(), set(), set()))
        for o in [*session.new, *(x for x in session.dirty if session.is_modified(x)), *session.deleted]:
            if (topic := TOPICS.get(type(o))) is None:
                continue
            topics.add(topic)
            if isinstance(o, m.Grievance):
                ids.add(o.id)
            elif isinstance(o, m.Incident):
                incidents.add(o.id)
            else:
                if gid := getattr(o, "grievance_id", None):
                    ids.add(gid)
                if iid := getattr(o, "incident_id", None):
                    incidents.add(iid)
    except Exception:  # a live update must never break saving a complaint
        log.exception("Live update could not be noted")


def _committed(session) -> None:
    topics, ids, incidents = session.info.pop("live", None) or ((), (), ())
    if topics:
        publish(Change(at=utcnow(), topics=frozenset(topics), ids=frozenset(ids), incidents=frozenset(incidents)))


def _rolled_back(session) -> None:
    session.info.pop("live", None)


def install(session_factory) -> None:
    for name, fn in (("after_flush", _note), ("after_commit", _committed), ("after_rollback", _rolled_back)):
        if not event.contains(session_factory, name, fn):
            event.listen(session_factory, name, fn)
