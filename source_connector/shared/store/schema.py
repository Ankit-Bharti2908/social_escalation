"""Database schema and connection helpers (SQLite, stdlib only)."""
import sqlite3
from pathlib import Path

# DB lives in data/ next to the raw drops.
DB_PATH = Path(__file__).resolve().parent.parent / "data" / "posts.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
    id                  TEXT PRIMARY KEY,   -- stable hash, prevents duplicates
    platform            TEXT NOT NULL,      -- linkedin | twitter
    author_name         TEXT,
    author_handle       TEXT,
    author_url          TEXT,
    followers           INTEGER,
    post_url            TEXT,
    posted_at           TEXT,               -- ISO date string
    text                TEXT,
    pb_mention_type     TEXT,               -- tag | mention | none
    pb_tagged           INTEGER,            -- 1 if @policybazaar style tag
    pb_mentioned        INTEGER,            -- 1 if name appears anywhere
    category            TEXT,               -- review | hiring | other
    sentiment           TEXT,               -- positive | negative | neutral
    likes               INTEGER,
    comments            INTEGER,
    shares              INTEGER,
    attachments         TEXT,               -- JSON array of attachment URLs
    hashtags            TEXT,               -- comma-separated
    collected_at        TEXT                -- when we ingested it
);
"""


def connect(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute(SCHEMA)
    # Migrate older DBs that predate newer columns.
    cols = {r[1] for r in conn.execute("PRAGMA table_info(posts)")}
    for name, decl in [("category", "TEXT"), ("author_url", "TEXT"),
                       ("followers", "INTEGER"), ("attachments", "TEXT")]:
        if name not in cols:
            conn.execute(f"ALTER TABLE posts ADD COLUMN {name} {decl}")
    conn.commit()
    return conn
