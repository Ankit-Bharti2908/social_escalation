"""Persistence for entries, classifications, replies, extractions, identities (sqlite3)."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

from .db import get_conn
from .dedup import compute_key
from .schemas import (
    AnalyticsSummary,
    CaseDetail,
    CaseRow,
    Category,
    Channel,
    Classification,
    Entry,
    Extraction,
    IdentityCandidate,
    IdentityResolution,
    Product,
    RcaAnalysis,
    RcaResult,
    Reply,
    RunTrace,
    TimeseriesPoint,
    TraceEvent,
)


def _row_to_entry(row: sqlite3.Row) -> Entry:
    return Entry(
        id=row["id"],
        channel=Channel(row["channel"]),
        author_handle=row["author_handle"],
        author_name=row["author_name"],
        subject=row["subject"],
        content=row["content"],
        url=row["url"],
        external_id=row["external_id"],
        metadata=json.loads(row["metadata"]),
        received_at=datetime.fromisoformat(row["received_at"]),
        created_at=datetime.fromisoformat(row["created_at"]),
    )


def _row_to_classification(row: sqlite3.Row) -> Classification:
    return Classification(
        id=row["id"],
        entry_id=row["entry_id"],
        classification=Category(row["classification"]),
        confidence=row["confidence"],
        reason=row["reason"],
        model=row["model"],
        created_at=datetime.fromisoformat(row["created_at"]),
    )


def _row_to_reply(row: sqlite3.Row) -> Reply:
    posted_at = row["posted_at"]
    return Reply(
        id=row["id"],
        entry_id=row["entry_id"],
        message=row["message"],
        category=Category(row["category"]) if row["category"] else None,
        model=row["model"],
        created_at=datetime.fromisoformat(row["created_at"]),
        posted=bool(row["posted"]),
        post_status=row["post_status"],
        posted_at=datetime.fromisoformat(posted_at) if posted_at else None,
    )


def _row_to_extraction(row: sqlite3.Row) -> Extraction:
    return Extraction(
        id=row["id"],
        entry_id=row["entry_id"],
        insured_name=row["insured_name"],
        insurer_name=row["insurer_name"],
        product=Product(row["product"]),
        policy_no=row["policy_no"],
        plan_name=row["plan_name"],
        vehicle_registration_number=row["vehicle_registration_number"],
        model=row["model"],
        created_at=datetime.fromisoformat(row["created_at"]),
    )


def _row_to_identity(row: sqlite3.Row) -> IdentityResolution:
    return IdentityResolution(
        id=row["id"],
        entry_id=row["entry_id"],
        identified=bool(row["identified"]),
        confidence=row["confidence"],
        candidate_count=row["candidate_count"],
        candidates=[IdentityCandidate(**c) for c in json.loads(row["candidates"])],
        created_at=datetime.fromisoformat(row["created_at"]),
    )


def insert_entry(entry: Entry) -> tuple[Entry, bool]:
    """Store the entry unless the same event already exists.

    Dedup is enforced by a UNIQUE index on ``dedup_key`` (see :mod:`app.dedup`), so even
    concurrent duplicate posts are safe. Returns ``(stored_entry, created)``: on a
    duplicate the pre-existing row is returned and ``created`` is ``False``.
    """
    key = compute_key(entry)
    with get_conn() as conn:
        try:
            conn.execute(
                """
                INSERT INTO entries
                    (id, channel, author_handle, author_name, subject, content, url,
                     external_id, metadata, dedup_key, received_at, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry.id,
                    entry.channel.value,
                    entry.author_handle,
                    entry.author_name,
                    entry.subject,
                    entry.content,
                    entry.url,
                    entry.external_id,
                    json.dumps(entry.metadata),
                    key,
                    entry.received_at.isoformat(),
                    entry.created_at.isoformat(),
                ),
            )
            return entry, True
        except sqlite3.IntegrityError:
            row = conn.execute(
                "SELECT * FROM entries WHERE dedup_key = ?", (key,)
            ).fetchone()
            return _row_to_entry(row), False


def get_entry(entry_id: str) -> Entry | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM entries WHERE id = ?", (entry_id,)).fetchone()
    return _row_to_entry(row) if row else None


def list_entries(
    channel: Channel | None = None, limit: int = 50, offset: int = 0
) -> list[Entry]:
    query = "SELECT * FROM entries"
    params: list = []
    if channel is not None:
        query += " WHERE channel = ?"
        params.append(channel.value)
    query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
    params += [limit, offset]
    with get_conn() as conn:
        rows = conn.execute(query, params).fetchall()
    return [_row_to_entry(r) for r in rows]


def insert_classification(c: Classification) -> Classification:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO classifications
                (id, entry_id, classification, confidence, reason, model, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                c.id,
                c.entry_id,
                c.classification.value,
                c.confidence,
                c.reason,
                c.model,
                c.created_at.isoformat(),
            ),
        )
    return c


def latest_classification(entry_id: str) -> Classification | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM classifications WHERE entry_id = ? "
            "ORDER BY created_at DESC LIMIT 1",
            (entry_id,),
        ).fetchone()
    return _row_to_classification(row) if row else None


def insert_reply(r: Reply) -> Reply:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO replies
                (id, entry_id, message, category, model, created_at, posted, post_status, posted_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                r.id,
                r.entry_id,
                r.message,
                r.category.value if r.category else None,
                r.model,
                r.created_at.isoformat(),
                1 if r.posted else 0,
                r.post_status,
                r.posted_at.isoformat() if r.posted_at else None,
            ),
        )
    return r


def latest_reply(entry_id: str) -> Reply | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM replies WHERE entry_id = ? ORDER BY created_at DESC LIMIT 1",
            (entry_id,),
        ).fetchone()
    return _row_to_reply(row) if row else None


def get_reply(reply_id: str) -> Reply | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM replies WHERE id = ?", (reply_id,)).fetchone()
    return _row_to_reply(row) if row else None


def update_reply_message(reply_id: str, message: str) -> None:
    """Persist an operator-edited reply body (without posting it)."""
    with get_conn() as conn:
        conn.execute("UPDATE replies SET message = ? WHERE id = ?", (message, reply_id))


def mark_reply_posted(reply_id: str, post_status: str, posted_at: datetime) -> None:
    """Record that a reply was published on its channel."""
    with get_conn() as conn:
        conn.execute(
            "UPDATE replies SET posted = 1, post_status = ?, posted_at = ? WHERE id = ?",
            (post_status, posted_at.isoformat(), reply_id),
        )


def insert_extraction(e: Extraction) -> Extraction:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO extractions
                (id, entry_id, insured_name, insurer_name, product, policy_no, plan_name,
                 vehicle_registration_number, model, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                e.id,
                e.entry_id,
                e.insured_name,
                e.insurer_name,
                e.product.value,
                e.policy_no,
                e.plan_name,
                e.vehicle_registration_number,
                e.model,
                e.created_at.isoformat(),
            ),
        )
    return e


def latest_extraction(entry_id: str) -> Extraction | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM extractions WHERE entry_id = ? ORDER BY created_at DESC LIMIT 1",
            (entry_id,),
        ).fetchone()
    return _row_to_extraction(row) if row else None


def insert_identity(r: IdentityResolution) -> IdentityResolution:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO identities
                (id, entry_id, identified, confidence, candidate_count, candidates, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                r.id,
                r.entry_id,
                1 if r.identified else 0,
                r.confidence,
                r.candidate_count,
                json.dumps([c.model_dump() for c in r.candidates]),
                r.created_at.isoformat(),
            ),
        )
    return r


def latest_identity(entry_id: str) -> IdentityResolution | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM identities WHERE entry_id = ? ORDER BY created_at DESC LIMIT 1",
            (entry_id,),
        ).fetchone()
    return _row_to_identity(row) if row else None


def _row_to_rca(row: sqlite3.Row) -> RcaAnalysis:
    return RcaAnalysis(
        id=row["id"],
        entry_id=row["entry_id"],
        lead_id=row["lead_id"],
        result=RcaResult(**json.loads(row["result"])),
        model=row["model"],
        created_at=datetime.fromisoformat(row["created_at"]),
    )


def insert_rca(r: RcaAnalysis) -> RcaAnalysis:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO rca_analyses (id, entry_id, lead_id, result, model, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (r.id, r.entry_id, r.lead_id, r.result.model_dump_json(), r.model, r.created_at.isoformat()),
        )
    return r


def latest_rca_for_lead(lead_id: str) -> RcaAnalysis | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM rca_analyses WHERE lead_id = ? ORDER BY created_at DESC LIMIT 1",
            (str(lead_id),),
        ).fetchone()
    return _row_to_rca(row) if row else None


def latest_rca_for_entry(entry_id: str) -> RcaAnalysis | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM rca_analyses WHERE entry_id = ? ORDER BY created_at DESC LIMIT 1",
            (entry_id,),
        ).fetchone()
    return _row_to_rca(row) if row else None


# ── projection (denormalized category/outcome/priority on entries) ────────── #
def update_entry_projection(entry_id: str, **fields) -> None:
    cols = [k for k in ("category", "outcome", "priority_score", "priority_band") if k in fields]
    if not cols:
        return
    sets = ", ".join(f"{c} = ?" for c in cols)
    params = [fields[c] for c in cols] + [entry_id]
    with get_conn() as conn:
        conn.execute(f"UPDATE entries SET {sets} WHERE id = ?", params)


# ── runs + trace events ───────────────────────────────────────────────────── #
def insert_run(run_id: str, entry_id: str, outcome: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO runs (id, entry_id, outcome, started_at) VALUES (?, ?, ?, ?)",
            (run_id, entry_id, outcome, datetime.now(timezone.utc).isoformat()),
        )


def insert_trace_events(run_id: str, events: list[TraceEvent]) -> None:
    now = datetime.now(timezone.utc).isoformat()
    rows = [
        (run_id, i, e.node, e.status, e.summary, json.dumps(e.data), now)
        for i, e in enumerate(events)
    ]
    with get_conn() as conn:
        conn.executemany(
            "INSERT INTO trace_events (run_id, seq, node, status, summary, data, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            rows,
        )


def run_events(run_id: str) -> list[TraceEvent]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM trace_events WHERE run_id = ? ORDER BY seq", (run_id,)
        ).fetchall()
    return [
        TraceEvent(node=r["node"], status=r["status"], summary=r["summary"], data=json.loads(r["data"]))
        for r in rows
    ]


def latest_run(entry_id: str) -> RunTrace | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM runs WHERE entry_id = ? ORDER BY started_at DESC LIMIT 1", (entry_id,)
        ).fetchone()
    if row is None:
        return None
    return RunTrace(
        run_id=row["id"], entry_id=row["entry_id"], outcome=row["outcome"],
        started_at=datetime.fromisoformat(row["started_at"]), events=run_events(row["id"]),
    )


def set_run_outcome(entry_id: str, outcome: str) -> None:
    """Update the latest run's outcome (e.g. after a human manually resolves identity
    and triggers RCA outside the original pipeline run). The case-detail header reads
    ``trace.outcome``, so this keeps it in sync with the projection."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id FROM runs WHERE entry_id = ? ORDER BY started_at DESC LIMIT 1", (entry_id,)
        ).fetchone()
        if row is not None:
            conn.execute("UPDATE runs SET outcome = ? WHERE id = ?", (outcome, row["id"]))


# ── case list + detail ────────────────────────────────────────────────────── #
def list_cases(
    sort: str = "priority", category: str | None = None, outcome: str | None = None,
    channel: str | None = None, band: str | None = None, limit: int = 50, offset: int = 0,
) -> list[CaseRow]:
    where, params = [], []
    if category:
        where.append("category = ?"); params.append(category)
    if outcome:
        where.append("outcome = ?"); params.append(outcome)
    if channel:
        where.append("channel = ?"); params.append(channel)
    if band:
        where.append("priority_band = ?"); params.append(band)
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    order = "priority_score DESC, created_at DESC" if sort == "priority" else "created_at DESC"
    query = f"SELECT * FROM entries{clause} ORDER BY {order} LIMIT ? OFFSET ?"
    params += [limit, offset]
    cases: list[CaseRow] = []
    with get_conn() as conn:
        rows = conn.execute(query, params).fetchall()
        for row in rows:
            eid = row["id"]
            ext = conn.execute(
                "SELECT insurer_name, product FROM extractions WHERE entry_id = ? "
                "ORDER BY created_at DESC LIMIT 1", (eid,)
            ).fetchone()
            ident = conn.execute(
                "SELECT identified FROM identities WHERE entry_id = ? ORDER BY created_at DESC LIMIT 1",
                (eid,),
            ).fetchone()
            has_rca = conn.execute(
                "SELECT 1 FROM rca_analyses WHERE entry_id = ? LIMIT 1", (eid,)
            ).fetchone() is not None
            cases.append(CaseRow(
                id=eid, channel=Channel(row["channel"]), author_handle=row["author_handle"],
                author_name=row["author_name"], content=row["content"],
                created_at=datetime.fromisoformat(row["created_at"]),
                category=Category(row["category"]) if row["category"] else None,
                outcome=row["outcome"], priority_score=row["priority_score"],
                priority_band=row["priority_band"],
                insurer=ext["insurer_name"] if ext else None,
                product=ext["product"] if ext else None,
                identified=bool(ident["identified"]) if ident else None,
                has_rca=has_rca,
            ))
    return cases


def get_case_detail(entry_id: str) -> CaseDetail | None:
    entry = get_entry(entry_id)
    if entry is None:
        return None
    with get_conn() as conn:
        prow = conn.execute(
            "SELECT priority_score, priority_band FROM entries WHERE id = ?", (entry_id,)
        ).fetchone()
    return CaseDetail(
        entry=entry,
        priority_score=prow["priority_score"] if prow else None,
        priority_band=prow["priority_band"] if prow else None,
        classification=latest_classification(entry_id),
        reply=latest_reply(entry_id),
        extraction=latest_extraction(entry_id),
        resolution=latest_identity(entry_id),
        rca=latest_rca_for_entry(entry_id),
        trace=latest_run(entry_id),
    )


# ── analytics ─────────────────────────────────────────────────────────────── #
def analytics_summary() -> AnalyticsSummary:
    with get_conn() as conn:
        def group(table: str, col: str, extra: str = "") -> dict[str, int]:
            rows = conn.execute(
                f"SELECT {col}, COUNT(*) FROM {table} WHERE {col} IS NOT NULL AND {col} != ''{extra} "
                f"GROUP BY {col}"
            ).fetchall()
            return {r[0]: r[1] for r in rows}

        total = conn.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
        by_category = group("entries", "category")
        by_outcome = group("entries", "outcome")
        by_channel = group("entries", "channel")
        by_band = group("entries", "priority_band")
        by_product = group("extractions", "product")
        by_insurer = group("extractions", "insurer_name")
        reply_entries = conn.execute("SELECT COUNT(DISTINCT entry_id) FROM replies").fetchone()[0]
        ident_total = conn.execute("SELECT COUNT(*) FROM identities").fetchone()[0]
        ident_yes = conn.execute("SELECT COUNT(*) FROM identities WHERE identified = 1").fetchone()[0]
        rca_count = conn.execute(
            "SELECT COUNT(DISTINCT entry_id) FROM rca_analyses WHERE entry_id IS NOT NULL"
        ).fetchone()[0]
        critical = conn.execute(
            "SELECT COUNT(*) FROM entries WHERE priority_band IN ('HIGH', 'CRITICAL')"
        ).fetchone()[0]
    return AnalyticsSummary(
        total=total, by_category=by_category, by_outcome=by_outcome, by_channel=by_channel,
        by_band=by_band, by_product=by_product, by_insurer=by_insurer,
        reply_rate=round(reply_entries / total, 3) if total else 0.0,
        identified_rate=round(ident_yes / ident_total, 3) if ident_total else 0.0,
        rca_count=rca_count, critical=critical,
    )


def analytics_timeseries(days: int = 30) -> list[TimeseriesPoint]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT substr(created_at, 1, 10) AS d, category, COUNT(*) AS n FROM entries "
            "GROUP BY d, category ORDER BY d"
        ).fetchall()
    by_day: dict[str, dict] = {}
    for r in rows:
        day = r["d"]
        cat = r["category"] or "UNCLASSIFIED"
        slot = by_day.setdefault(day, {"total": 0, "by_category": {}})
        slot["total"] += r["n"]
        slot["by_category"][cat] = slot["by_category"].get(cat, 0) + r["n"]
    points = [
        TimeseriesPoint(day=d, total=v["total"], by_category=v["by_category"])
        for d, v in sorted(by_day.items())
    ]
    return points[-days:] if days else points
