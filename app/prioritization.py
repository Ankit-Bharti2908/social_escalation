"""Attention / virality scoring and the composite worklist priority.

Design is grounded in established ranking models, adapted to sparse manual snapshots:

* Heavy-tailed engagement counts are **log-scaled** before they enter any score
  (a like and a millionth like are not equally informative) — standard practice for
  social counts and the basis of Reddit's "hot" ranking (log10 of score).
* "Trending potential" is the **velocity** (first derivative) of weighted engagement,
  with an **acceleration** check (second derivative) — the same intuition as Twitter's
  trend detection (rate/anomaly of mention volume) and Hacker News' time-pressure rank.
* A **half-life time-decay** (Reddit/HN gravity) pulls stale cases down so accelerating
  ones rise — `decay = 0.5 ** (hours_since_activity / HALF_LIFE_H)`.
* The composite **priority** is a weighted, min-max-normalized blend of heterogeneous
  factors — the RICE / WSJF (cost-of-delay) school of prioritization — combining business
  severity, regulatory exposure, reach/virality, blast-radius (reposts), author influence,
  identity actionability, sentiment and recency.

All functions are pure and operate on plain dicts/lists so they are unit-testable.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone

# Weighted "interaction volume": a reshare reaches far more than a like; views are cheap.
W_LIKE, W_COMMENT, W_SHARE, W_VIEW = 1, 3, 5, 0.01

HALF_LIFE_H = 48.0          # engagement attention half-life (hours)
ATTENTION_LOG_CAP = 6.0     # log10(1+E) == 6  (1e6 weighted) -> attention 1.0
INFLUENCE_LOG_CAP = 7.0     # log10(1+followers) == 7 (10M followers) -> influence 1.0
VELOCITY_LOG_CAP = 4.0      # log10(1+v/hr) == 4 (1e4 weighted/hr) -> velocity 1.0

# Composite-priority weights (sum to 1.0). See module docstring for the rationale.
W = {
    "severity": 0.22,
    "regulatory": 0.15,
    "virality": 0.22,
    "blast": 0.12,
    "influence": 0.07,
    "sentiment": 0.07,
    "identity": 0.07,
    "recency": 0.08,
}


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def _log_norm(x: float, cap: float) -> float:
    return _clamp(math.log10(1.0 + max(0.0, x)) / cap)


def weighted_engagement(likes: int, comments: int, shares: int, views: int) -> int:
    return int(round(W_LIKE * likes + W_COMMENT * comments + W_SHARE * shares + W_VIEW * views))


def _parse(ts) -> datetime | None:
    if ts is None:
        return None
    if isinstance(ts, datetime):
        return ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
    try:
        d = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def virality(
    snapshots: list[dict],
    *,
    followers: int | None = None,
    posted_at=None,
    now: datetime | None = None,
) -> dict:
    """Score a post's attention + trending potential from its engagement snapshots.

    Each snapshot: {captured_at, likes, comments, shares, views}. Works with a single
    snapshot (cold start: velocity is implied from total/age). Returns:
      {attention, influence, velocity (E/hr), velocity_score, virality, trending}.
    """
    now = now or datetime.now(timezone.utc)
    if not snapshots:
        infl = _log_norm(followers or 0, INFLUENCE_LOG_CAP)
        return {"attention": 0.0, "influence": infl, "velocity": 0.0,
                "velocity_score": 0.0, "virality": 0.0, "trending": False}

    snaps = sorted(snapshots, key=lambda s: _parse(s.get("captured_at")) or now)
    es = [weighted_engagement(s.get("likes", 0), s.get("comments", 0),
                              s.get("shares", 0), s.get("views", 0)) for s in snaps]
    e_now = es[-1]
    last_at = _parse(snaps[-1].get("captured_at")) or now
    attention = _log_norm(e_now, ATTENTION_LOG_CAP)
    influence = _log_norm(followers or 0, INFLUENCE_LOG_CAP)

    def hours(a: datetime | None, b: datetime | None) -> float:
        if not a or not b:
            return 0.0
        return max(0.0, (b - a).total_seconds() / 3600.0)

    # Velocity = first derivative of weighted engagement (per hour).
    accel_factor = 1.0
    if len(es) >= 2:
        dt = hours(_parse(snaps[-2].get("captured_at")), last_at) or 0.25
        velocity = max(0.0, (es[-1] - es[-2]) / max(dt, 0.1))
        if len(es) >= 3:  # acceleration: compare the two most recent velocities
            dt0 = hours(_parse(snaps[-3].get("captured_at")),
                        _parse(snaps[-2].get("captured_at"))) or 0.25
            v_prev = max(0.0, (es[-2] - es[-3]) / max(dt0, 0.1))
            if velocity > 1.25 * v_prev and velocity > 0:
                accel_factor = 1.30
            elif velocity < 0.8 * v_prev:
                accel_factor = 0.80
    else:
        # Cold start: imply velocity from total accumulated over the post's age.
        age = hours(_parse(posted_at), last_at) or 24.0
        velocity = e_now / max(age, 1.0)

    velocity_score = _log_norm(velocity, VELOCITY_LOG_CAP)

    # Time-decay so attention that stopped moving fades (Reddit/HN gravity).
    decay = 0.5 ** (hours(last_at, now) / HALF_LIFE_H)
    freshness = 0.4 + 0.6 * decay

    score = _clamp(accel_factor * freshness *
                   (0.40 * attention + 0.15 * influence + 0.45 * velocity_score))
    trending = bool(accel_factor > 1.0 or velocity_score >= 0.6)
    return {
        "attention": round(attention, 4), "influence": round(influence, 4),
        "velocity": round(velocity, 2), "velocity_score": round(velocity_score, 4),
        "virality": round(score, 4), "trending": trending,
    }


def blast_radius(cluster_size: int) -> float:
    """0..1 — how widely the same issue has been reposted. 1 repost→0, ~10→~1.0."""
    return _clamp(math.log2(1 + max(0, cluster_size)) / math.log2(11))


def _identity_factor(identity_tier: int | None) -> float:
    return {1: 1.0, 2: 0.6}.get(identity_tier or 0, 0.4)


def _sentiment_factor(sentiment: str | None) -> float:
    return {"negative": 1.0, "neutral": 0.5, "positive": 0.0}.get(sentiment or "neutral", 0.5)


def _recency_factor(last_activity, now: datetime | None = None) -> float:
    now = now or datetime.now(timezone.utc)
    d = _parse(last_activity)
    if not d:
        return 0.5
    h = max(0.0, (now - d).total_seconds() / 3600.0)
    return 0.3 + 0.7 * (0.5 ** (h / 72.0))  # 3-day half-life of urgency


def priority(case: dict, *, vir: float = 0.0, cluster_size: int = 1,
             now: datetime | None = None) -> float:
    """Composite 0..100 worklist priority. Resolved / non-workable cases score 0."""
    if case.get("resolved") or case.get("workable") == 0:
        return 0.0
    factors = {
        "severity": _clamp((case.get("severity") or 3) / 5.0),
        "regulatory": 1.0 if case.get("is_grievance") else 0.0,
        "virality": _clamp(vir),
        "blast": blast_radius(cluster_size),
        "influence": _log_norm(case.get("author_followers") or 0, INFLUENCE_LOG_CAP),
        "sentiment": _sentiment_factor(case.get("sentiment")),
        "identity": _identity_factor(case.get("identity_tier")),
        "recency": _recency_factor(case.get("last_engagement_at") or case.get("updated_at"), now),
    }
    score = sum(W[k] * factors[k] for k in W)
    return round(100.0 * _clamp(score), 1)
