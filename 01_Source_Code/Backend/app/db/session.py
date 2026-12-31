from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    pass


IS_SQLITE = settings.database_url.startswith("sqlite")

engine = create_engine(
    settings.database_url,
    # SQLite lets one transaction write at a time; the others wait up to 30 seconds for their turn
    connect_args={"check_same_thread": False, "timeout": 30} if IS_SQLITE else {},
)

if IS_SQLITE:

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fk(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def begin_write(db) -> None:
    """Take SQLite's write lock now, before "read the last number, then write the next one".

    Two reasons: nobody can read the same number in between, and a request never waits for the database while it holds a
    Python lock that the current writer needs (that deadlock made simultaneous complaints fail with "database is locked").
    So the order is always: first this, then any Python lock. Released by the commit or rollback."""
    conn = db.connection()
    if conn.dialect.name == "sqlite" and not conn.connection.driver_connection.in_transaction:
        conn.connection.driver_connection.execute("BEGIN IMMEDIATE")


def init_db() -> None:
    from app.db import models  # noqa: F401  (registers tables)

    Base.metadata.create_all(engine)
    _add_missing_columns()
    if IS_SQLITE:
        _append_only("security_events", "security_reviews", "identity_access", "task_updates")
        _protect_audit()
    from app.db.views import create_views

    create_views(engine)


def _protect_audit() -> None:
    """On a live server the database itself refuses to change the audit history. With the demonstration on, the ledger page may edit
    one row to show that the hash chain finds it."""
    from sqlalchemy import text

    if not settings.demo_tamper_enabled:
        return _append_only("audit_log")
    with engine.begin() as conn:
        for what in ("update", "delete"):
            conn.execute(text(f"DROP TRIGGER IF EXISTS audit_log_no_{what}"))


def _append_only(*tables: str) -> None:
    """Nobody edits or removes these rows through the application, not even an administrator."""
    from sqlalchemy import text

    with engine.begin() as conn:
        for t in tables:
            for what in ("UPDATE", "DELETE"):
                conn.execute(text(f"CREATE TRIGGER IF NOT EXISTS {t}_no_{what.lower()} BEFORE {what} ON {t} "
                                  f"BEGIN SELECT RAISE(ABORT, '{t} is append-only'); END"))


def _add_missing_columns() -> None:
    """Tiny forward-only migration: add nullable columns that newer code defines but an
    existing database lacks (create_all never alters existing tables)."""
    from sqlalchemy import inspect, text

    insp = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name not in have and col.nullable:
                    ddl = col.type.compile(dialect=engine.dialect)
                    conn.execute(text(f'ALTER TABLE {table.name} ADD COLUMN "{col.name}" {ddl}'))
            for index in table.indexes:  # an index on a column that was just added
                index.create(conn, checkfirst=True)
