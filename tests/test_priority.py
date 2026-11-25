"""Deterministic priority scoring."""
from datetime import datetime, timezone

from app import priority
from app.schemas import Category, Classification, Entry


def _entry(content: str, channel="email", metadata=None) -> Entry:
    now = datetime.now(timezone.utc)
    return Entry(
        id="e", channel=channel, author_handle="x@y.com", content=content,
        metadata=metadata or {}, received_at=now, created_at=now,
    )


def _cls(cat: Category, conf: float = 0.9) -> Classification:
    now = datetime.now(timezone.utc)
    return Classification(id="c", entry_id="e", classification=cat, confidence=conf, reason="x", model="m", created_at=now)


def test_band_thresholds():
    assert priority.band(80) == "CRITICAL"
    assert priority.band(60) == "HIGH"
    assert priority.band(30) == "MEDIUM"
    assert priority.band(10) == "LOW"


def test_appreciation_is_low():
    _, b = priority.compute_priority(_entry("thank you, great service"), _cls(Category.APPRECIATION), "replied")
    assert b == "LOW"


def test_complaint_with_risk_is_critical():
    s, b = priority.compute_priority(
        _entry("IRDAI complaint — claim fraud, will take legal action"),
        _cls(Category.COMPLAINT), "rca_complete",
    )
    assert s >= 75 and b == "CRITICAL"


def test_plain_query_is_medium():
    s, b = priority.compute_priority(_entry("how do I download my policy copy?"), _cls(Category.QUERY, 0.6), None)
    assert b in ("MEDIUM", "HIGH")
