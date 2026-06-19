"""Bulk-ingest social complaints from a CSV through the real /api/complaints pipeline.

Each row -> one SocialPost -> create_complaint (LLM structures, adjudicates, tracks).
Same post_url is idempotent (dedup by deterministic mention_id). Usage:

    PYTHONIOENCODING=utf-8 python scripts/ingest_csv.py [data/sample_complaints.csv]
"""
from __future__ import annotations

import csv
import json
import sys
import urllib.request
from datetime import datetime, timezone

API = "http://127.0.0.1:8000/api/complaints"


def _int(v: str, default: int = 0) -> int:
    v = (v or "").strip()
    return int(v) if v else default


def row_to_post(r: dict) -> dict:
    captured = datetime.now(timezone.utc).isoformat()
    return {
        "post_url": r["post_url"].strip(),
        "platform": r["platform"].strip(),
        "author_handle": r.get("author_handle", "").strip() or None,
        "author_name": r.get("author_name", "").strip() or None,
        "author_followers": _int(r.get("author_followers", "")),
        "content": r["content"].strip(),
        "engagement": {
            "likes": _int(r.get("likes", "")),
            "comments": _int(r.get("comments", "")),
            "shares": _int(r.get("shares", "")),
            "views": _int(r.get("views", "")),
            "captured_at": captured,
        },
        "posted_at": r.get("posted_at", "").strip() or None,
    }


def post(payload: dict) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        API, data=data, headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    path = sys.argv[1] if len(sys.argv) > 1 else "data/sample_complaints.csv"
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    print(f"Ingesting {len(rows)} posts from {path}\n" + "-" * 78)
    for i, r in enumerate(rows, 1):
        payload = row_to_post(r)
        try:
            res = post(payload)
            print(
                f"[{i:2}/{len(rows)}] {payload['platform']:<10} {payload['author_handle'] or '-':<18} "
                f"case={res.get('case_id'):<26} cluster={res.get('cluster_id')} "
                f"prio={res.get('priority')} status={res.get('status')}"
            )
        except Exception as e:  # noqa: BLE001
            body = getattr(e, "read", lambda: b"")()
            print(f"[{i:2}/{len(rows)}] ERROR {payload['post_url']}: {e} {body[:200]!r}")
    print("-" * 78 + "\nDone.")


if __name__ == "__main__":
    main()
