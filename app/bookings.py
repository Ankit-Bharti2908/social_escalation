"""Booking reference data: import the booking-detail CSV into SQLite and query it.

The CSV is large (~100 MB / 400k+ rows), so we import it once into a separate, indexed
SQLite database (``bookings_db_path``) and query that — never scan the CSV per request.

Import / rebuild:  uv run python -m app.bookings
"""
from __future__ import annotations

import csv
import sqlite3
from pathlib import Path

from .config import settings

_SCHEMA = """
CREATE TABLE IF NOT EXISTS bookings (
    rowid               INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_date        TEXT,
    lead_id             TEXT,
    customer_id         TEXT,
    insured_name        TEXT,
    product             TEXT,
    insurer             TEXT,
    plan_name           TEXT,
    status              TEXT,
    policy_no           TEXT,
    registration_number TEXT,
    policy_no_norm      TEXT,
    regno_norm          TEXT,
    insured_name_norm   TEXT
);
"""

_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_bookings_policy ON bookings(policy_no_norm);
CREATE INDEX IF NOT EXISTS idx_bookings_regno ON bookings(regno_norm);
CREATE INDEX IF NOT EXISTS idx_bookings_name ON bookings(insured_name_norm);
"""

_INSERT = """
INSERT INTO bookings
    (booking_date, lead_id, customer_id, insured_name, product, insurer, plan_name,
     status, policy_no, registration_number, policy_no_norm, regno_norm, insured_name_norm)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""

_SELECT = (
    "SELECT booking_date, lead_id, customer_id, insured_name, product, insurer, "
    "plan_name, status, policy_no, registration_number FROM bookings"
)


def norm_name(s: str | None) -> str:
    """Lowercase + collapse whitespace, for case-insensitive name matching."""
    return " ".join((s or "").split()).lower()


def norm_id(s: str | None) -> str:
    """Keep only alphanumerics, uppercased — normalizes policy / registration numbers
    (the CSV's policy numbers carry a literal ``''`` prefix and embedded separators)."""
    return "".join(ch for ch in (s or "") if ch.isalnum()).upper()


def _connect() -> sqlite3.Connection:
    Path(settings.bookings_db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.bookings_db_path)
    conn.row_factory = sqlite3.Row
    return conn


def _record_to_row(r: dict) -> tuple:
    return (
        r.get("booking_date"),
        r.get("lead_id"),
        r.get("customer_id"),
        r.get("insured_name"),
        r.get("product"),
        r.get("insurer"),
        r.get("plan_name"),
        r.get("status"),
        r.get("policy_no"),
        r.get("registration_number"),
        norm_id(r.get("policy_no")),
        norm_id(r.get("registration_number")),
        norm_name(r.get("insured_name")),
    )


def init_schema() -> None:
    with _connect() as conn:
        conn.executescript(_SCHEMA)
        conn.executescript(_INDEXES)
        conn.commit()


def add_bookings(records: list[dict]) -> None:
    """Insert booking records (used by the importer and by tests)."""
    with _connect() as conn:
        conn.executescript(_SCHEMA)
        conn.executemany(_INSERT, [_record_to_row(r) for r in records])
        conn.commit()


def count() -> int:
    try:
        with _connect() as conn:
            return conn.execute("SELECT COUNT(*) AS c FROM bookings").fetchone()["c"]
    except sqlite3.OperationalError:
        return 0


def _query(where: str, params: tuple, limit: int) -> list[dict]:
    try:
        with _connect() as conn:
            rows = conn.execute(
                f"{_SELECT} WHERE {where} LIMIT ?", (*params, limit)
            ).fetchall()
            return [dict(r) for r in rows]
    except sqlite3.OperationalError:  # bookings not imported yet
        return []


def by_policy(policy_no_norm: str, limit: int = 10) -> list[dict]:
    return _query("policy_no_norm = ?", (policy_no_norm,), limit) if policy_no_norm else []


def by_regno(regno_norm: str, limit: int = 10) -> list[dict]:
    return _query("regno_norm = ?", (regno_norm,), limit) if regno_norm else []


def by_name(name_norm: str, product: str | None = None, limit: int = 25) -> list[dict]:
    if not name_norm:
        return []
    if product:
        return _query(
            "insured_name_norm = ? AND lower(product) = lower(?)",
            (name_norm, product),
            limit,
        )
    return _query("insured_name_norm = ?", (name_norm,), limit)


# CSV column name (lowercased) for each of our fields.
_CSV_MAP = {
    "booking_date": "bookingdate",
    "lead_id": "leadid",
    "customer_id": "customerid",
    "insured_name": "insuredname",
    "product": "product",
    "insurer": "insurerfullname",
    "plan_name": "planname",
    "status": "status",
    "policy_no": "policyno",
    "registration_number": "registrationnumber",
}


def import_bookings(csv_path: str | None = None, batch_size: int = 5000) -> int:
    """(Re)build the bookings table from the CSV. Returns the resulting row count."""
    csv_path = csv_path or settings.bookings_csv_path
    with _connect() as conn:
        conn.executescript(_SCHEMA)
        conn.execute("DELETE FROM bookings")
        # Drop indexes for faster bulk insert; recreate afterwards.
        for name in ("idx_bookings_policy", "idx_bookings_regno", "idx_bookings_name"):
            conn.execute(f"DROP INDEX IF EXISTS {name}")

        with open(csv_path, newline="", encoding="utf-8-sig", errors="replace") as f:
            reader = csv.reader(f)
            header = [h.strip().strip('"').strip().lower() for h in next(reader)]
            idx = {name: i for i, name in enumerate(header)}

            def get(row: list[str], field: str) -> str | None:
                i = idx.get(_CSV_MAP[field])
                return row[i] if i is not None and i < len(row) else None

            batch: list[tuple] = []
            for row in reader:
                rec = {field: get(row, field) for field in _CSV_MAP}
                rec["policy_no"] = (rec.get("policy_no") or "").lstrip("'") or None
                batch.append(_record_to_row(rec))
                if len(batch) >= batch_size:
                    conn.executemany(_INSERT, batch)
                    batch = []
            if batch:
                conn.executemany(_INSERT, batch)

        conn.executescript(_INDEXES)
        conn.commit()
    return count()


if __name__ == "__main__":
    print(f"Importing bookings from {settings.bookings_csv_path} ...")
    total = import_bookings()
    print(f"Imported {total} booking rows into {settings.bookings_db_path}")
