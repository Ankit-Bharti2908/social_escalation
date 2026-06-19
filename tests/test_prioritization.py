from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app import clustering, prioritization


def _snap(when, likes=0, comments=0, shares=0, views=0):
    return {"captured_at": when.isoformat(), "likes": likes, "comments": comments,
            "shares": shares, "views": views}


def test_virality_cold_start_single_snapshot():
    now = datetime(2026, 6, 19, 12, tzinfo=timezone.utc)
    posted = now - timedelta(hours=2)
    v = prioritization.virality(
        [_snap(now, likes=1000, comments=200, shares=300, views=50000)],
        followers=100000, posted_at=posted.isoformat(), now=now)
    assert 0 < v["attention"] <= 1
    assert v["velocity"] > 0  # implied from total / age
    assert 0 <= v["virality"] <= 1


def test_virality_detects_acceleration():
    now = datetime(2026, 6, 19, 12, tzinfo=timezone.utc)
    snaps = [
        _snap(now - timedelta(hours=4), likes=10, shares=1),
        _snap(now - timedelta(hours=2), likes=60, shares=10),
        _snap(now, likes=400, shares=120),  # sharp acceleration
    ]
    v = prioritization.virality(snaps, followers=5000, now=now)
    assert v["trending"] is True
    assert v["virality"] > 0.3


def test_virality_decays_when_stale():
    now = datetime(2026, 6, 19, 12, tzinfo=timezone.utc)
    fresh = prioritization.virality(
        [_snap(now - timedelta(hours=1), likes=500, shares=80),
         _snap(now, likes=520, shares=82)], now=now)
    stale = prioritization.virality(
        [_snap(now - timedelta(days=10), likes=500, shares=80),
         _snap(now - timedelta(days=9), likes=520, shares=82)], now=now)
    assert stale["virality"] < fresh["virality"]


def test_priority_resolved_case_is_zero():
    assert prioritization.priority({"resolved": 1, "severity": 5, "workable": 1}) == 0.0
    assert prioritization.priority({"workable": 0, "severity": 5}) == 0.0


def test_priority_grievance_outranks_routine():
    base = {"workable": 1, "severity": 3, "sentiment": "negative", "identity_tier": 1}
    grievance = prioritization.priority({**base, "severity": 5, "is_grievance": 1}, vir=0.5)
    routine = prioritization.priority({**base, "is_grievance": 0}, vir=0.1)
    assert grievance > routine
    assert 0 <= grievance <= 100


def test_blast_radius_grows_with_reposts():
    assert prioritization.blast_radius(1) < prioritization.blast_radius(5)
    assert prioritization.blast_radius(10) <= 1.0


def test_cluster_matching_by_label_and_identifier():
    clusters = [{
        "cluster_id": "cl-1", "signature": clustering.signature("health claim delay"),
        "member_ids": {"claim:3021434"},
    }]
    # exact label match
    assert clustering.match_cluster(
        clustering.signature("health claim delay"), set(), clusters) == "cl-1"
    # fuzzy label match
    assert clustering.match_cluster(
        clustering.signature("health claims delay"), set(), clusters) == "cl-1"
    # shared identifier wins regardless of label
    assert clustering.match_cluster(
        clustering.signature("totally unrelated"), {"claim:3021434"}, clusters) == "cl-1"
    # no match -> new cluster
    assert clustering.match_cluster(
        clustering.signature("refund not received"), {"claim:999"}, clusters) is None
