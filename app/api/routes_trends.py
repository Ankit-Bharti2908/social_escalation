"""Trends — repost clusters ranked by aggregate attention / virality."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.trace.store import get_store

router = APIRouter(prefix="/api")


@router.get("/trends")
def trends(open_only: bool = True):
    clusters = get_store().list_clusters()
    rows = []
    for c in clusters:
        if open_only and c.get("status") == "resolved":
            continue
        if (c.get("size") or 0) < 1:
            continue
        rows.append({k: c.get(k) for k in (
            "cluster_id", "label", "origin_case_id", "size", "total_engagement",
            "velocity", "virality", "priority", "status", "created_at", "updated_at")})
    rows.sort(key=lambda r: (r.get("priority") or 0, r.get("virality") or 0), reverse=True)
    return {"count": len(rows), "trends": rows}


@router.get("/trends/{cluster_id}")
def trend_detail(cluster_id: str):
    store = get_store()
    cluster = store.get_cluster(cluster_id)
    if not cluster:
        raise HTTPException(status_code=404, detail="trend not found")
    members = store.cluster_members(cluster_id)
    return {"cluster": cluster, "members": members}
