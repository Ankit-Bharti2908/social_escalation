"""SQLite access: connection helper + schema bootstrap.

We use the stdlib ``sqlite3`` driver (no ORM). Endpoints are sync ``def`` functions,
so FastAPI runs them in a threadpool and the blocking DB calls don't stall the loop.
A fresh connection per operation keeps things simple and thread-safe for SQLite.

(Booking reference data lives in a separate DB — see :mod:`app.bookings`.)
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .config import settings

CREATE_ENTRIES = """
CREATE TABLE IF NOT EXISTS entries (
    id            TEXT PRIMARY KEY,
    channel       TEXT NOT NULL,
    author_handle TEXT NOT NULL,
    author_name   TEXT,
    subject       TEXT,
    content       TEXT NOT NULL,
    url           TEXT,
    external_id   TEXT,
    metadata      TEXT NOT NULL DEFAULT '{}',
    dedup_key     TEXT,
    received_at   TEXT NOT NULL,
    created_at    TEXT NOT NULL
);
"""

CREATE_CLASSIFICATIONS = """
CREATE TABLE IF NOT EXISTS classifications (
    id             TEXT PRIMARY KEY,
    entry_id       TEXT NOT NULL,
    classification TEXT NOT NULL,
    confidence     REAL NOT NULL,
    reason         TEXT NOT NULL,
    model          TEXT NOT NULL,
    created_at     TEXT NOT NULL,
    FOREIGN KEY (entry_id) REFERENCES entries(id)
);
"""

CREATE_REPLIES = """
CREATE TABLE IF NOT EXISTS replies (
    id         TEXT PRIMARY KEY,
    entry_id   TEXT NOT NULL,
    message    TEXT NOT NULL,
    category   TEXT,
    model      TEXT NOT NULL,
    created_at TEXT NOT NULL,
    posted     INTEGER NOT NULL DEFAULT 0,
    post_status TEXT,
    posted_at  TEXT,
    FOREIGN KEY (entry_id) REFERENCES entries(id)
);
"""

CREATE_EXTRACTIONS = """
CREATE TABLE IF NOT EXISTS extractions (
    id           TEXT PRIMARY KEY,
    entry_id     TEXT NOT NULL,
    insured_name TEXT,
    insurer_name TEXT,
    product      TEXT NOT NULL,
    policy_no    TEXT,
    plan_name    TEXT,
    vehicle_registration_number TEXT,
    model        TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    FOREIGN KEY (entry_id) REFERENCES entries(id)
);
"""

CREATE_IDENTITIES = """
CREATE TABLE IF NOT EXISTS identities (
    id              TEXT PRIMARY KEY,
    entry_id        TEXT NOT NULL,
    identified      INTEGER NOT NULL,
    confidence      REAL NOT NULL,
    candidate_count INTEGER NOT NULL,
    candidates      TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    FOREIGN KEY (entry_id) REFERENCES entries(id)
);
"""

CREATE_RCA = """
CREATE TABLE IF NOT EXISTS rca_analyses (
    id         TEXT PRIMARY KEY,
    entry_id   TEXT,
    lead_id    TEXT NOT NULL,
    result     TEXT NOT NULL,
    model      TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""

CREATE_RUNS = """
CREATE TABLE IF NOT EXISTS runs (
    id         TEXT PRIMARY KEY,
    entry_id   TEXT NOT NULL,
    outcome    TEXT NOT NULL,
    started_at TEXT NOT NULL
);
"""

CREATE_TRACE_EVENTS = """
CREATE TABLE IF NOT EXISTS trace_events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id     TEXT NOT NULL,
    seq        INTEGER NOT NULL,
    node       TEXT NOT NULL,
    status     TEXT NOT NULL,
    summary    TEXT NOT NULL,
    data       TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
"""

INDEXES = """
CREATE INDEX IF NOT EXISTS idx_entries_channel ON entries(channel);
CREATE INDEX IF NOT EXISTS idx_entries_created ON entries(created_at);
CREATE UNIQUE INDEX IF NOT EXISTS idx_entries_dedup ON entries(dedup_key);
CREATE INDEX IF NOT EXISTS idx_class_entry ON classifications(entry_id);
CREATE INDEX IF NOT EXISTS idx_reply_entry ON replies(entry_id);
CREATE INDEX IF NOT EXISTS idx_extract_entry ON extractions(entry_id);
CREATE INDEX IF NOT EXISTS idx_identity_entry ON identities(entry_id);
CREATE INDEX IF NOT EXISTS idx_rca_lead ON rca_analyses(lead_id);
CREATE INDEX IF NOT EXISTS idx_rca_entry ON rca_analyses(entry_id);
CREATE INDEX IF NOT EXISTS idx_runs_entry ON runs(entry_id);
CREATE INDEX IF NOT EXISTS idx_trace_run ON trace_events(run_id);
CREATE INDEX IF NOT EXISTS idx_entries_priority ON entries(priority_score);
"""


def _connect() -> sqlite3.Connection:
    Path(settings.db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = _connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, decl: str) -> None:
    """Add a column to an existing table if it's missing (lightweight migration)."""
    existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")


def init_db() -> None:
    """Create/upgrade the schema. Safe to call repeatedly."""
    with get_conn() as conn:
        conn.execute(CREATE_ENTRIES)
        _ensure_column(conn, "entries", "dedup_key", "TEXT")  # upgrade older dbs
        conn.execute(CREATE_CLASSIFICATIONS)
        conn.execute(CREATE_REPLIES)
        # reply post-state (upgrade older dbs)
        _ensure_column(conn, "replies", "posted", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "replies", "post_status", "TEXT")
        _ensure_column(conn, "replies", "posted_at", "TEXT")
        conn.execute(CREATE_EXTRACTIONS)
        _ensure_column(conn, "extractions", "vehicle_registration_number", "TEXT")
        conn.execute(CREATE_IDENTITIES)
        conn.execute(CREATE_RCA)
        conn.execute(CREATE_RUNS)
        conn.execute(CREATE_TRACE_EVENTS)
        # denormalized projection columns on entries (for fast lists + analytics)
        _ensure_column(conn, "entries", "category", "TEXT")
        _ensure_column(conn, "entries", "outcome", "TEXT")
        _ensure_column(conn, "entries", "priority_score", "INTEGER")
        _ensure_column(conn, "entries", "priority_band", "TEXT")
        conn.executescript(INDEXES)
