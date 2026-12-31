"""One consistent copy of the SQLite database per day, next to it on the same disk.

The disk snapshots of a host copy the file while it is being written, so a restored database could be damaged. These copies are
made through SQLite itself and checked, and the snapshot then contains them. They do not protect against losing the disk."""
import logging
import sqlite3
from contextlib import closing
from pathlib import Path

from app.config import settings
from app.utils import utcnow

log = logging.getLogger("pratisaad.backup")
PATTERN = "pratisaad-*.db"


def make_backup() -> Path | None:
    folder = settings.backup_dir
    if folder is None or not settings.database_url.startswith("sqlite"):
        return None
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"pratisaad-{utcnow():%Y%m%d}.db"
    if target.exists():
        return target
    part = target.with_suffix(".part")
    part.unlink(missing_ok=True)
    with closing(sqlite3.connect(settings.database_url.split("///", 1)[-1], timeout=30)) as src, closing(sqlite3.connect(part)) as dst:
        src.backup(dst, pages=500)
        if dst.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise RuntimeError("The copy of the database is damaged")
    part.replace(target)
    for old in sorted(folder.glob(PATTERN))[:-settings.backup_keep]:  # only copies made by this job
        old.unlink()
    return target


def scheduled_job() -> None:
    try:
        make_backup()
    except Exception:
        log.exception("The daily copy of the database failed")
