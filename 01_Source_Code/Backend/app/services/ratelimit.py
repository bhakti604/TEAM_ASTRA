"""Small in-memory request limits (one process, which is how the app runs)."""
import threading
import time
from collections import deque

from fastapi import HTTPException, Request

from app.config import settings

_hits: dict[str, deque] = {}
_lock = threading.Lock()


def client_ip(request: Request) -> str:
    """The caller's IP. X-Forwarded-For is trusted only when the server says it is behind a proxy
    (TRUST_PROXY_HEADERS); otherwise anyone could forge it to dodge the limits."""
    if settings.trust_proxy_headers:
        fwd = request.headers.get("x-forwarded-for", "")
        if fwd:
            return fwd.split(",")[-1].strip()  # the entry our own proxy added
    return request.client.host if request.client else "unknown"


def count(key: str, window_s: int) -> int:
    now = time.time()
    with _lock:
        q = _hits.get(key)
        while q and q[0] < now - window_s:
            q.popleft()
        if not q:
            _hits.pop(key, None)
        return len(q or ())


def hit(key: str) -> None:
    with _lock:
        _hits.setdefault(key, deque()).append(time.time())


def limit(key: str, max_hits: int, window_s: int, message: str = "Too many requests. Please wait a moment and try again.") -> None:
    if not settings.rate_limits_enabled:
        return
    if count(key, window_s) >= max_hits:
        raise HTTPException(429, message, headers={"Retry-After": str(window_s)})
    hit(key)


def reset() -> None:
    with _lock:
        _hits.clear()
