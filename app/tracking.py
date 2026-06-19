"""Engagement tracking, clustering and metric recomputation.

This is the live layer that keeps running *after* adjudication: every new engagement
snapshot updates the post's virality and the case's composite priority, and rolls those
up into the repost cluster (trend) the case belongs to. Tracking stops when a case becomes
terminal (`resolved=1`) — at which point its priority drops out of the active worklist.
"""
from __future__ import annotations

import hashlib
import json

from app import clustering, prioritization
from app.schemas import Engagement, SocialPost
from app.spine.ingest.social_intake import PostAnalysisWire
from app.trace.events import now_iso
from app.trace.store import get_store

TERMINAL_STATUSES = {
    "dismissed", "auto_posted", "human_approved", "rejected", "resolved",
    "grievance_closed",
}


def _cluster_id(origin_case_id: str) -> str:
    return "cl-" + hashlib.sha1(origin_case_id.encode("utf-8")).hexdigest()[:10]


# ── intake ───────────────────────────────────────────────────────────────────
def record_post(case_id: str, post: SocialPost, analysis: PostAnalysisWire,
                identifiers: list[dict]) -> str:
    """Persist the rich post, its first engagement snapshot, and assign a cluster."""
    store = get_store()
    store.upsert_post(
        case_id, post_url=post.post_url, platform=post.platform.value,
        author_handle=post.author_handle, author_name=post.author_name,
        author_followers=post.author_followers, content=post.content,
        attachments=[a.model_dump() for a in post.attachments],
        top_comments=[c.model_dump() for c in post.top_comments],
        topic_label=analysis.topic_label.strip().lower(),
        topic_keywords=[k.lower() for k in analysis.topic_keywords],
        summary=analysis.summary,
        posted_at=post.posted_at.isoformat() if post.posted_at else now_iso(),
    )
    store.upsert_case(
        case_id, post_url=post.post_url, author_followers=post.author_followers,
        topic_label=analysis.topic_label.strip().lower(), summary=analysis.summary,
        posted_at=post.posted_at.isoformat() if post.posted_at else now_iso(),
    )
    # First engagement reading from the intake form.
    e = post.engagement
    add_engagement(case_id, e, recompute=False)

    cid = assign_cluster(case_id, analysis.topic_label, identifiers)
    recompute_cluster(cid)
    return cid


def assign_cluster(case_id: str, topic_label: str, identifiers: list[dict]) -> str:
    store = get_store()
    sig = clustering.signature(topic_label)
    ids = clustering.hard_ids(identifiers)

    rows = store.list_clusters()
    for r in rows:
        r["member_ids"] = set(json.loads(r["member_ids"]) if r.get("member_ids") else [])
    matched = clustering.match_cluster(sig, ids, rows)

    if matched:
        existing = store.get_cluster(matched)
        member_ids = set(json.loads(existing["member_ids"]) if existing.get("member_ids") else [])
        member_ids |= ids
        store.upsert_cluster(matched, member_ids=json.dumps(sorted(member_ids)))
        store.upsert_case(case_id, cluster_id=matched)
        return matched

    new_id = _cluster_id(case_id)
    store.upsert_cluster(
        new_id, label=topic_label.strip().lower() or "general complaint", signature=sig,
        member_ids=json.dumps(sorted(ids)), origin_case_id=case_id, size=1, status="open")
    store.upsert_case(case_id, cluster_id=new_id)
    return new_id


# ── engagement ─────────────────────────────────────────────────────────────--
def add_engagement(case_id: str, engagement: Engagement, *, recompute: bool = True) -> None:
    store = get_store()
    total = prioritization.weighted_engagement(
        engagement.likes, engagement.comments, engagement.shares, engagement.views)
    store.add_snapshot(
        case_id, captured_at=(engagement.captured_at.isoformat()
                              if engagement.captured_at else now_iso()),
        likes=engagement.likes, comments=engagement.comments,
        shares=engagement.shares, views=engagement.views, total=total)
    if recompute:
        recompute_case_metrics(case_id)
        case = store.read_case(case_id)["case"] or {}
        if case.get("cluster_id"):
            recompute_cluster(case["cluster_id"])


# ── recomputation ─────────────────────────────────────────────────────────────
def _update_case(case_id: str, cluster_size: int) -> dict:
    store = get_store()
    case = store.read_case(case_id)["case"]
    if not case:
        return {}
    snaps = store.list_snapshots(case_id)
    resolved = 1 if case.get("status") in TERMINAL_STATUSES else 0

    vir = prioritization.virality(
        snaps, followers=case.get("author_followers"), posted_at=case.get("posted_at"))
    latest = snaps[-1] if snaps else {}
    metrics = {
        "likes": latest.get("likes", 0), "comments": latest.get("comments", 0),
        "shares": latest.get("shares", 0), "views": latest.get("views", 0),
        "engagement_total": latest.get("total", 0),
        "last_engagement_at": latest.get("captured_at") if latest else None,
        "velocity": vir["velocity"], "attention": vir["attention"],
        "virality": vir["virality"], "trending": 1 if vir["trending"] else 0,
        "resolved": resolved,
    }
    case_for_priority = {**case, **metrics}
    metrics["priority"] = prioritization.priority(
        case_for_priority, vir=vir["virality"], cluster_size=cluster_size)
    store.upsert_case(case_id, **metrics)
    return {**case_for_priority, **metrics}


def recompute_case_metrics(case_id: str) -> dict:
    store = get_store()
    case = store.read_case(case_id)["case"] or {}
    size = 1
    if case.get("cluster_id"):
        size = max(1, len(store.cluster_members(case["cluster_id"])))
    return _update_case(case_id, size)


def recompute_cluster(cluster_id: str) -> dict:
    store = get_store()
    members = store.cluster_members(cluster_id)
    size = max(1, len(members))
    # Recompute every member with the updated blast radius, then aggregate.
    refreshed = [_update_case(m["case_id"], size) for m in members]
    refreshed = [m for m in refreshed if m]

    total_engagement = sum(m.get("engagement_total", 0) for m in refreshed)
    velocity = sum(m.get("velocity", 0) for m in refreshed)
    virality = max((m.get("virality", 0) for m in refreshed), default=0.0)
    priority = max((m.get("priority", 0) for m in refreshed), default=0.0)
    origin = min(refreshed, key=lambda m: m.get("posted_at") or m.get("created_at") or "",
                 default=None)
    all_resolved = bool(refreshed) and all(m.get("resolved") for m in refreshed)

    fields = {
        "size": size, "total_engagement": total_engagement,
        "velocity": round(velocity, 2), "virality": virality, "priority": priority,
        "status": "resolved" if all_resolved else "open",
    }
    if origin:
        fields["origin_case_id"] = origin["case_id"]
        if origin.get("topic_label"):
            fields["label"] = origin["topic_label"]
    store.upsert_cluster(cluster_id, **fields)
    return store.get_cluster(cluster_id) or {}
