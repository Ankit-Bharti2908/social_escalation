-- Trace / read-model schema. WAL set at connect time (PRAGMA in store.py).

CREATE TABLE IF NOT EXISTS cases (
    case_id        TEXT PRIMARY KEY,
    mention_id     TEXT,
    source         TEXT,          -- platform (twitter|instagram|facebook|youtube|...)
    sub_source     TEXT,
    author         TEXT,
    text           TEXT,
    -- new|triaged|dismissed|investigating|awaiting_identifier|awaiting_review
    -- |auto_posted|escalated|resolved|grievance_open|grievance_closed|inconclusive
    status         TEXT,
    workable       INTEGER,
    product        TEXT,
    issue_type     TEXT,
    sub_issue_type TEXT,
    severity       INTEGER,
    sentiment      TEXT,
    dismissal_reason TEXT,
    identity_tier  INTEGER,
    route          TEXT,
    fault          TEXT,
    proposed_owner TEXT,
    confidence     REAL,
    is_grievance   INTEGER DEFAULT 0,
    grievance_id   TEXT,
    -- social-intake + tracking columns
    post_url         TEXT,
    author_followers INTEGER,
    topic_label      TEXT,
    summary          TEXT,
    cluster_id       TEXT,
    posted_at        TEXT,
    likes            INTEGER DEFAULT 0,
    comments         INTEGER DEFAULT 0,
    shares           INTEGER DEFAULT 0,
    views            INTEGER DEFAULT 0,
    engagement_total INTEGER DEFAULT 0,
    last_engagement_at TEXT,
    velocity         REAL DEFAULT 0,   -- weighted interactions / hour
    attention        REAL DEFAULT 0,   -- 0..1 current reach/attention
    virality         REAL DEFAULT 0,   -- 0..1 composite trend score
    trending         INTEGER DEFAULT 0,-- 1 if engagement is accelerating
    priority         REAL DEFAULT 0,   -- 0..100 composite worklist priority
    resolved         INTEGER DEFAULT 0,-- 1 once terminal (tracking stops)
    created_at     TEXT,
    updated_at     TEXT
);

-- One row per ingested social post (rich manual-intake record).
CREATE TABLE IF NOT EXISTS posts (
    case_id          TEXT PRIMARY KEY,
    post_url         TEXT,
    platform         TEXT,
    author_handle    TEXT,
    author_name      TEXT,
    author_followers INTEGER,
    content          TEXT,
    attachments      TEXT,   -- JSON array
    top_comments     TEXT,   -- JSON array
    topic_label      TEXT,
    topic_keywords   TEXT,   -- JSON array
    summary          TEXT,
    posted_at        TEXT,
    created_at       TEXT
);

-- Time series of engagement observations (manual snapshots).
CREATE TABLE IF NOT EXISTS engagement_snapshots (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id     TEXT,
    captured_at TEXT,
    likes       INTEGER DEFAULT 0,
    comments    INTEGER DEFAULT 0,
    shares      INTEGER DEFAULT 0,
    views       INTEGER DEFAULT 0,
    total       INTEGER DEFAULT 0
);

-- A cluster groups reposts of the same underlying issue into one trend.
CREATE TABLE IF NOT EXISTS clusters (
    cluster_id       TEXT PRIMARY KEY,
    label            TEXT,
    signature        TEXT,   -- normalized topic label used for matching
    member_ids       TEXT,   -- JSON array: union of members' hard identifiers
    origin_case_id   TEXT,
    size             INTEGER DEFAULT 1,
    total_engagement INTEGER DEFAULT 0,
    velocity         REAL DEFAULT 0,
    virality         REAL DEFAULT 0,
    priority         REAL DEFAULT 0,
    status           TEXT DEFAULT 'open',
    created_at       TEXT,
    updated_at       TEXT
);

CREATE TABLE IF NOT EXISTS events (
    rowid        INTEGER PRIMARY KEY AUTOINCREMENT,   -- monotonic ordering key
    event_id     TEXT UNIQUE,
    case_id      TEXT,
    ts           TEXT,
    node         TEXT,
    phase        TEXT,
    kind         TEXT,
    summary      TEXT,
    data         TEXT,   -- JSON
    evidence_ids TEXT,   -- JSON array
    iter         INTEGER,
    latency_ms   INTEGER,
    model        TEXT,
    tokens       INTEGER
);

CREATE INDEX IF NOT EXISTS idx_events_case    ON events(case_id, rowid);
CREATE INDEX IF NOT EXISTS idx_cases_status   ON cases(status);
CREATE INDEX IF NOT EXISTS idx_cases_created  ON cases(created_at);
CREATE INDEX IF NOT EXISTS idx_cases_product  ON cases(product);
CREATE INDEX IF NOT EXISTS idx_cases_priority ON cases(priority);
CREATE INDEX IF NOT EXISTS idx_cases_cluster  ON cases(cluster_id);
CREATE INDEX IF NOT EXISTS idx_snap_case      ON engagement_snapshots(case_id, id);
