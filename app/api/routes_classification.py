"""Classification Review — serves the sampled validation set (human ORM label vs our
triage) so the desk can review how the agent is classifying. Backed by the artifact
written by scripts/build_review_dataset.py.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from fastapi import APIRouter

router = APIRouter(prefix="/api")

_PATH = Path("data/classification_review.json")


@router.get("/classification-review")
def classification_review():
    if not _PATH.exists():
        return {"count": 0, "rows": [], "stats": {}}
    rows = json.loads(_PATH.read_text(encoding="utf-8"))

    tp = sum(r["human_workable"] and r["ours_workable"] for r in rows)
    fn = sum(r["human_workable"] and not r["ours_workable"] for r in rows)
    fp = sum(not r["human_workable"] and r["ours_workable"] for r in rows)
    tn = sum(not r["human_workable"] and not r["ours_workable"] for r in rows)
    tot = len(rows) or 1
    stats = {
        "total": len(rows),
        "agree": tp + tn,
        "agree_pct": round(100 * (tp + tn) / tot, 1),
        "confusion": {"tp": tp, "fn": fn, "fp": fp, "tn": tn},
        "human_workable": sum(r["human_workable"] for r in rows),
        "ours_workable": sum(r["ours_workable"] for r in rows),
        "issue_mix": dict(Counter(r["issue_type"] for r in rows if r["ours_workable"])),
    }
    return {"count": len(rows), "rows": rows, "stats": stats}
