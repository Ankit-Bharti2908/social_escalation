"""SQLite-backed trace store (WAL). Concurrent graph-writer + API-reader safe for the PoC.

`emit(...)` is the one helper every LangGraph node calls. Keep writes one-directional
(state -> events); never reconstruct graph state from this store.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from functools import lru_cache
from pathlib import Path

from app.config import settings
from app.trace.events import TraceEvent, now_iso

_MIGRATIONS = Path(__file__).with_name("migrations.sql")


class TraceStore:
    def __init__(self, path: str):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=30, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        return conn

    def _init(self) -> None:
        with self._connect() as c:
            c.executescript(_MIGRATIONS.read_text(encoding="utf-8"))

    # ── writes ───────────────────────────────────────────────────────────────
    def append_event(self, ev: TraceEvent) -> None:
        with self._lock, self._connect() as c:
            c.execute(
                """INSERT OR IGNORE INTO events
                   (event_id, case_id, ts, node, phase, kind, summary, data,
                    evidence_ids, iter, latency_ms, model, tokens)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (ev.event_id, ev.case_id, ev.ts, ev.node, ev.phase, ev.kind, ev.summary,
                 json.dumps(ev.data, default=str), json.dumps(ev.evidence_ids),
                 ev.iter, ev.latency_ms, ev.model, ev.tokens),
            )

    def reset(self) -> None:
        with self._lock, self._connect() as c:
            for tbl in ("events", "cases", "posts", "engagement_snapshots", "clusters"):
                c.execute(f"DELETE FROM {tbl}")

    def upsert_case(self, case_id: str, **fields) -> None:
        fields = {k: v for k, v in fields.items() if v is not None}
        fields["updated_at"] = now_iso()
        with self._lock, self._connect() as c:
            exists = c.execute("SELECT 1 FROM cases WHERE case_id=?", (case_id,)).fetchone()
            if exists is None:
                fields.setdefault("created_at", now_iso())
                cols = ["case_id", *fields.keys()]
                placeholders = ",".join("?" * len(cols))
                c.execute(
                    f"INSERT INTO cases ({','.join(cols)}) VALUES ({placeholders})",
                    [case_id, *fields.values()],
                )
            else:
                sets = ",".join(f"{k}=?" for k in fields)
                c.execute(f"UPDATE cases SET {sets} WHERE case_id=?",
                          [*fields.values(), case_id])

    # ── reads ────────────────────────────────────────────────────────────────
    def read_case(self, case_id: str) -> dict:
        with self._connect() as c:
            case = c.execute("SELECT * FROM cases WHERE case_id=?", (case_id,)).fetchone()
            evs = c.execute(
                "SELECT * FROM events WHERE case_id=? ORDER BY rowid", (case_id,)
            ).fetchall()
        return {
            "case": dict(case) if case else None,
            "events": [self._row_event(e) for e in evs],
        }

    def list_cases(self, **filters) -> list[dict]:
        clauses, params = [], []
        for key in ("status", "source", "product", "issue_type"):
            if filters.get(key):
                clauses.append(f"{key}=?")
                params.append(filters[key])
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        with self._connect() as c:
            rows = c.execute(
                f"SELECT * FROM cases{where} ORDER BY severity DESC, updated_at DESC",
                params,
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def _row_event(e: sqlite3.Row) -> dict:
        d = dict(e)
        d["data"] = json.loads(d["data"]) if d.get("data") else {}
        d["evidence_ids"] = json.loads(d["evidence_ids"]) if d.get("evidence_ids") else []
        return d

    # ── social posts ─────────────────────────────────────────────────────────
    def upsert_post(self, case_id: str, **fields) -> None:
        for k in ("attachments", "top_comments", "topic_keywords"):
            if k in fields and not isinstance(fields[k], str):
                fields[k] = json.dumps(fields[k] or [])
        fields.setdefault("created_at", now_iso())
        with self._lock, self._connect() as c:
            exists = c.execute("SELECT 1 FROM posts WHERE case_id=?", (case_id,)).fetchone()
            if exists is None:
                cols = ["case_id", *fields.keys()]
                c.execute(f"INSERT INTO posts ({','.join(cols)}) "
                          f"VALUES ({','.join('?' * len(cols))})", [case_id, *fields.values()])
            else:
                sets = ",".join(f"{k}=?" for k in fields)
                c.execute(f"UPDATE posts SET {sets} WHERE case_id=?", [*fields.values(), case_id])

    def get_post(self, case_id: str) -> dict | None:
        with self._connect() as c:
            row = c.execute("SELECT * FROM posts WHERE case_id=?", (case_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        for k in ("attachments", "top_comments", "topic_keywords"):
            d[k] = json.loads(d[k]) if d.get(k) else []
        return d

    # ── engagement snapshots ─────────────────────────────────────────────────
    def add_snapshot(self, case_id: str, *, captured_at: str, likes: int, comments: int,
                     shares: int, views: int, total: int) -> None:
        with self._lock, self._connect() as c:
            c.execute(
                "INSERT INTO engagement_snapshots "
                "(case_id, captured_at, likes, comments, shares, views, total) "
                "VALUES (?,?,?,?,?,?,?)",
                (case_id, captured_at, likes, comments, shares, views, total))

    def list_snapshots(self, case_id: str) -> list[dict]:
        with self._connect() as c:
            rows = c.execute(
                "SELECT * FROM engagement_snapshots WHERE case_id=? ORDER BY id", (case_id,)
            ).fetchall()
        return [dict(r) for r in rows]

    # ── clusters ─────────────────────────────────────────────────────────────
    def upsert_cluster(self, cluster_id: str, **fields) -> None:
        fields["updated_at"] = now_iso()
        with self._lock, self._connect() as c:
            exists = c.execute("SELECT 1 FROM clusters WHERE cluster_id=?", (cluster_id,)).fetchone()
            if exists is None:
                fields.setdefault("created_at", now_iso())
                cols = ["cluster_id", *fields.keys()]
                c.execute(f"INSERT INTO clusters ({','.join(cols)}) "
                          f"VALUES ({','.join('?' * len(cols))})", [cluster_id, *fields.values()])
            else:
                sets = ",".join(f"{k}=?" for k in fields)
                c.execute(f"UPDATE clusters SET {sets} WHERE cluster_id=?",
                          [*fields.values(), cluster_id])

    def list_clusters(self) -> list[dict]:
        with self._connect() as c:
            rows = c.execute("SELECT * FROM clusters ORDER BY priority DESC, virality DESC").fetchall()
        return [dict(r) for r in rows]

    def get_cluster(self, cluster_id: str) -> dict | None:
        with self._connect() as c:
            row = c.execute("SELECT * FROM clusters WHERE cluster_id=?", (cluster_id,)).fetchone()
        return dict(row) if row else None

    def cluster_members(self, cluster_id: str) -> list[dict]:
        with self._connect() as c:
            rows = c.execute(
                "SELECT * FROM cases WHERE cluster_id=? ORDER BY priority DESC", (cluster_id,)
            ).fetchall()
        return [dict(r) for r in rows]

    # ── analytics (leadership dashboard) ─────────────────────────────────────
    def _grouped(self, c: sqlite3.Connection, sql: str, params=()) -> dict:
        return {(k if k is not None else "—"): v for k, v in c.execute(sql, params).fetchall()}

    def summary(self) -> dict:
        with self._connect() as c:
            total = c.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
            workable = c.execute("SELECT COUNT(*) FROM cases WHERE workable=1").fetchone()[0]
            by_status = self._grouped(c, "SELECT status, COUNT(*) FROM cases GROUP BY status")
            by_route = self._grouped(
                c, "SELECT route, COUNT(*) FROM cases WHERE route IS NOT NULL GROUP BY route")
            by_fault = self._grouped(
                c, "SELECT fault, COUNT(*) FROM cases WHERE fault IS NOT NULL AND fault!='' GROUP BY fault")
            grievances = c.execute("SELECT COUNT(*) FROM cases WHERE is_grievance=1").fetchone()[0]
            active = c.execute(
                "SELECT COUNT(*) FROM cases WHERE workable=1 AND COALESCE(resolved,0)=0").fetchone()[0]
            awaiting = c.execute(
                "SELECT COUNT(*) FROM cases WHERE status IN "
                "('awaiting_review','awaiting_identifier')").fetchone()[0]
            trending = c.execute("SELECT COUNT(*) FROM cases WHERE trending=1").fetchone()[0]
            high_priority = c.execute("SELECT COUNT(*) FROM cases WHERE priority>=60").fetchone()[0]
            engagement = c.execute("SELECT COALESCE(SUM(engagement_total),0) FROM cases").fetchone()[0]
            clusters = c.execute("SELECT COUNT(*) FROM clusters").fetchone()[0]
            multi = c.execute("SELECT COUNT(*) FROM clusters WHERE size>1").fetchone()[0]
        routed = sum(by_route.values()) or 1
        return {
            "total_cases": total, "workable": workable, "active": active, "awaiting": awaiting,
            "by_status": by_status, "by_route": by_route, "by_fault": by_fault,
            "grievances": grievances, "trending": trending, "high_priority": high_priority,
            "total_engagement": engagement, "clusters": clusters, "reposted_trends": multi,
            "auto_post_rate": round(by_route.get("auto_post", 0) / routed, 3),
            "escalate_rate": round(by_route.get("escalate", 0) / routed, 3),
        }

    def priority_distribution(self) -> list[dict]:
        buckets = [("Critical", 75, 101), ("High", 60, 75), ("Medium", 40, 60),
                   ("Low", 20, 40), ("Minimal", 0, 20)]
        with self._connect() as c:
            out = []
            for label, lo, hi in buckets:
                n = c.execute(
                    "SELECT COUNT(*) FROM cases WHERE workable=1 AND COALESCE(resolved,0)=0 "
                    "AND priority>=? AND priority<?", (lo, hi)).fetchone()[0]
                out.append({"band": label, "count": n})
        return out

    def issue_breakdown(self) -> dict:
        with self._connect() as c:
            return self._grouped(
                c, "SELECT issue_type, COUNT(*) FROM cases "
                   "WHERE workable=1 AND issue_type IS NOT NULL GROUP BY issue_type")

    def trend_by_day(self) -> list[dict]:
        with self._connect() as c:
            rows = c.execute(
                "SELECT substr(created_at,1,10) d, route, COUNT(*) n FROM cases "
                "WHERE route IS NOT NULL GROUP BY d, route ORDER BY d").fetchall()
        out: dict[str, dict] = {}
        for d, route, n in rows:
            out.setdefault(d, {"day": d}).update({route: n})
        return list(out.values())

    def channel_mix(self) -> list[dict]:
        with self._connect() as c:
            rows = c.execute(
                "SELECT source, "
                "SUM(CASE WHEN workable=1 THEN 1 ELSE 0 END) workable, COUNT(*) total "
                "FROM cases WHERE source IS NOT NULL GROUP BY source ORDER BY total DESC").fetchall()
        return [{"source": s, "workable": w, "total": t} for s, w, t in rows]

    def dismissal_histogram(self) -> dict:
        with self._connect() as c:
            return self._grouped(
                c, "SELECT dismissal_reason, COUNT(*) FROM cases "
                   "WHERE status='dismissed' GROUP BY dismissal_reason")

    def owner_breakdown(self) -> dict:
        with self._connect() as c:
            return self._grouped(
                c, "SELECT proposed_owner, COUNT(*) FROM cases "
                   "WHERE proposed_owner IS NOT NULL AND proposed_owner!='' GROUP BY proposed_owner")


@lru_cache(maxsize=4)
def get_store(path: str | None = None) -> TraceStore:
    return TraceStore(path or settings.trace_db_path)


def emit(
    case_id: str,
    node: str,
    phase: str,
    kind: str,
    summary: str = "",
    *,
    evidence_ids: list | None = None,
    iter: int = 0,
    model: str | None = None,
    tokens: int | None = None,
    latency_ms: int | None = None,
    **data,
) -> None:
    """Append one TraceEvent. Extra kwargs land in the JSON `data` column."""
    get_store().append_event(
        TraceEvent(
            case_id=case_id, node=node, phase=phase, kind=kind, summary=summary,
            data=data, evidence_ids=evidence_ids or [], iter=iter,
            model=model, tokens=tokens, latency_ms=latency_ms,
        )
    )
