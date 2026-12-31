"""Password hashing (scrypt, standard library) and signed session tokens (HMAC-SHA256).

    python -m app.services.passwords hash      # asks for a password, prints a hash for ADMIN_PASSWORD_HASH

Token = base64url(json payload) + "." + base64url(hmac). The payload holds who (sub), role (citizen /
officer) and expiry; nothing secret. Changing AUTH_SECRET signs everyone out.
"""
import base64
import hashlib
import hmac
import json
import logging
import secrets
import time

from app.config import settings

N, R, P = 2 ** 14, 8, 1


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=N, r=R, p=P, dklen=32)
    return f"scrypt${N}${R}${P}${_b64(salt)}${_b64(dk)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, dk = stored.split("$")
        if algo != "scrypt":
            return False
        got = hashlib.scrypt(password.encode(), salt=_unb64(salt), n=int(n), r=int(r), p=int(p), dklen=len(_unb64(dk)))
        return hmac.compare_digest(got, _unb64(dk))
    except (ValueError, TypeError):
        return False


_runtime_secret: bytes | None = None


def _secret() -> bytes:
    global _runtime_secret
    if settings.auth_secret.strip():
        return settings.auth_secret.strip().encode()
    if _runtime_secret is None:
        logging.getLogger(__name__).warning("AUTH_SECRET is not set: using a random secret; sessions end on restart.")
        _runtime_secret = secrets.token_bytes(32)
    return _runtime_secret


def make_token(sub: str, role: str, hours: int, version: str = "") -> str:
    body = _b64(json.dumps({"sub": sub, "role": role, "exp": int(time.time() + hours * 3600), "v": version},
                           separators=(",", ":")).encode())
    sig = _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def version_of(password_hash: str) -> str:
    """Changes when the password changes, so old sessions stop working. Reveals nothing about the hash."""
    return hashlib.sha256(password_hash.encode()).hexdigest()[:12]


def read_token(token: str) -> dict | None:
    """The payload if the token is genuine and not expired, else None."""
    try:
        body, sig = token.split(".")
        good = _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, good):
            return None
        data = json.loads(_unb64(body))
        if not isinstance(data, dict) or data.get("exp", 0) < time.time():
            return None
        return data
    except (ValueError, TypeError, json.JSONDecodeError):
        return None


if __name__ == "__main__":
    import getpass
    import sys

    if sys.argv[1:] != ["hash"]:
        raise SystemExit("usage: python -m app.services.passwords hash")
    pw = getpass.getpass("New admin password (min 12 characters): ")
    if len(pw) < 12 or pw != getpass.getpass("Repeat: "):
        raise SystemExit("Passwords differ or are shorter than 12 characters.")
    print(hash_password(pw))
