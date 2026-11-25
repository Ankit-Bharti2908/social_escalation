"""Storage layer: SQLite read/write for structured posts."""
import json

from .schema import connect, DB_PATH

COLS = [
    "id", "platform", "author_name", "author_handle", "author_url", "followers",
    "post_url", "posted_at", "text", "pb_mention_type", "pb_tagged", "pb_mentioned",
    "category", "sentiment", "likes", "comments", "shares", "attachments",
    "hashtags", "collected_at",
]


def _row_to_dict(row):
    """Convert a DB row to a dict, decoding attachments JSON back to a list."""
    d = dict(row)
    if "attachments" in d:
        try:
            d["attachments"] = json.loads(d["attachments"]) if d["attachments"] else []
        except (ValueError, TypeError):
            d["attachments"] = []
    return d


def save_posts(posts, db_path=DB_PATH):
    """Upsert a list of structured post dicts. Returns (inserted, skipped)."""
    conn = connect(db_path)
    inserted = skipped = 0
    placeholders = ", ".join("?" for _ in COLS)
    sql = f"INSERT OR IGNORE INTO posts ({', '.join(COLS)}) VALUES ({placeholders})"
    with conn:
        for p in posts:
            vals = []
            for c in COLS:
                v = p.get(c)
                if c == "attachments":
                    v = json.dumps(v or [])
                vals.append(v)
            cur = conn.execute(sql, vals)
            if cur.rowcount:
                inserted += 1
            else:
                skipped += 1
    conn.close()
    return inserted, skipped


def all_posts(db_path=DB_PATH):
    conn = connect(db_path)
    rows = [_row_to_dict(r) for r in conn.execute("SELECT * FROM posts ORDER BY posted_at DESC")]
    conn.close()
    return rows


def tagged_posts(db_path=DB_PATH):
    """Only posts where PolicyBazaar is actually tagged or mentioned."""
    conn = connect(db_path)
    rows = [
        _row_to_dict(r)
        for r in conn.execute(
            "SELECT * FROM posts WHERE pb_mentioned = 1 ORDER BY posted_at DESC"
        )
    ]
    conn.close()
    return rows


def reviews_only(db_path=DB_PATH):
    """Customer-review posts only — hiring/recruitment noise excluded."""
    conn = connect(db_path)
    rows = [
        _row_to_dict(r)
        for r in conn.execute(
            "SELECT * FROM posts WHERE category = 'review' ORDER BY collected_at DESC"
        )
    ]
    conn.close()
    return rows


def tagged_only(db_path=DB_PATH):
    """Only posts that actually @-tagged or #-tagged PolicyBazaar."""
    conn = connect(db_path)
    rows = [
        _row_to_dict(r)
        for r in conn.execute(
            "SELECT * FROM posts WHERE pb_tagged = 1 ORDER BY posted_at DESC"
        )
    ]
    conn.close()
    return rows


def stats(db_path=DB_PATH):
    conn = connect(db_path)
    row = conn.execute(
        """
        SELECT
          COUNT(*)                                   AS total,
          SUM(pb_mentioned)                          AS mentions,
          SUM(pb_tagged)                             AS tags,
          SUM(sentiment = 'positive')                AS positive,
          SUM(sentiment = 'negative')                AS negative,
          SUM(sentiment = 'neutral')                 AS neutral
        FROM posts
        """
    ).fetchone()
    conn.close()
    return dict(row)
