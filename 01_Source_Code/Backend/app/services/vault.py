"""Encryption for what must be kept but not lie open in the database: who filed a confidential complaint, the words before
masking, private drafts and original photos.

The key is IDENTITY_KEY, or on a developer's computer a file outside the project folder. A copy of the database alone
therefore does not reveal anybody."""
import base64
import hashlib
import hmac
import json
import os
import secrets
import subprocess
from functools import lru_cache
from pathlib import Path

from cryptography.fernet import Fernet

from app.config import settings

KEY_FILE = Path.home() / ".pratisaad" / "identity.key"


def private_file(path: Path, text: str) -> None:
    """Write a file that only the current user can read."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(mode=0o600, exist_ok=True)
    if os.name == "nt":
        subprocess.run(["icacls", str(path), "/inheritance:r", "/grant:r", f"{os.environ.get('USERNAME', '')}:F"], capture_output=True, check=False)
    path.write_text(text, encoding="utf-8")


def on_server() -> bool:
    return settings.production or bool(os.environ.get("RENDER") or os.environ.get("VERCEL"))


@lru_cache(1)
def _secret() -> bytes:
    if settings.identity_key:
        return settings.identity_key.encode()
    if on_server():  # a file there disappears with the next deployment
        if settings.auth_secret:
            return b"identity:" + settings.auth_secret.encode()
        raise RuntimeError("Set IDENTITY_KEY: confidential complaints cannot be protected without it")
    if not KEY_FILE.exists():
        private_file(KEY_FILE, secrets.token_urlsafe(48))
    return KEY_FILE.read_text(encoding="utf-8").strip().encode()


@lru_cache(1)
def _box() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"box:" + _secret()).digest()))


def seal(data: dict) -> str:
    return _box().encrypt(json.dumps(data, ensure_ascii=False).encode()).decode()


def unseal(sealed: str) -> dict:
    return json.loads(_box().decrypt(sealed.encode()))


def seal_bytes(data: bytes) -> bytes:
    return _box().encrypt(data)


def unseal_bytes(data: bytes) -> bytes:
    return _box().decrypt(data)


def owner_key(user_id: int) -> str:
    """Lets a citizen find their own confidential cases. Useless without the key."""
    return hmac.new(_secret(), f"owner:{user_id}".encode(), hashlib.sha256).hexdigest()


# ---------- private codes of anonymous complaints ----------
_ALPHABET = "ABCDEFGHJKMNPQRSTVWXYZ0123456789"  # 32 characters, without I, L, O, U


def new_code() -> str:
    """30 characters = 150 random bits, in groups that can be written down."""
    raw = "".join(secrets.choice(_ALPHABET) for _ in range(30))
    return "-".join(raw[i:i + 5] for i in range(0, 30, 5))


def verifier(code: str) -> str | None:
    """The only thing that is stored. A plain hash is enough: nobody can try 2^150 codes."""
    clean = "".join(ch for ch in code.upper() if ch.isalnum()).replace("O", "0").replace("I", "1").replace("L", "1")
    return hashlib.sha256(b"private-code:" + clean.encode()).hexdigest() if len(clean) == 30 else None
