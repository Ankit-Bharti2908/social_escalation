"""Deterministic priority scoring for an entry → (score 0-100, band).

Transparent, fast, free: a base by detected category, a nudge for confident
complaints/queries, a bump for risk keywords (IRDAI / legal / fraud / …), a bump for the
pipeline outcome, and a small bump for high social engagement.
"""
from __future__ import annotations

from .schemas import Category, Classification, Entry

RISK_KEYWORDS = [
    "irdai", "irda", "ombudsman", "consumer court", "consumer forum", "fraud", "legal action",
    "legal notice", "lawyer", "police", "cheated", "harassment", "harass", "defraud", "scam",
    "senior citizen",
]

_BASE = {
    Category.COMPLAINT: 55,
    Category.QUERY: 35,
    Category.FEEDBACK: 25,
    Category.LEAD: 25,
    Category.APPRECIATION: 10,
    Category.NEWS: 8,
    Category.SPAM: 0,
    Category.OTHER: 30,
}
_OUTCOME_BUMP = {"needs_human": 15, "rca_complete": 10, "info_requested": 5}


def band(score: int) -> str:
    if score >= 75:
        return "CRITICAL"
    if score >= 50:
        return "HIGH"
    if score >= 25:
        return "MEDIUM"
    return "LOW"


def compute_priority(
    entry: Entry, classification: Classification | None, outcome: str | None = None
) -> tuple[int, str]:
    cat = classification.classification if classification else None
    score = float(_BASE.get(cat, 30))

    if classification and cat in (Category.COMPLAINT, Category.QUERY):
        score += classification.confidence * 10

    text = (entry.content or "").lower()
    hits = sum(1 for kw in RISK_KEYWORDS if kw in text)
    score += min(hits * 12, 36)

    if outcome:
        score += _OUTCOME_BUMP.get(outcome, 0)

    meta = entry.metadata or {}
    followers = meta.get("followers") or 0
    likes = (meta.get("engagement") or {}).get("likes") or 0
    if followers and followers > 5000:
        score += 6
    if likes and likes > 100:
        score += 4

    s = max(0, min(100, round(score)))
    return s, band(s)
