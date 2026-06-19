"""Production ingress — manual social-post intake + engagement tracking.

POST /api/complaints            create a case from one social post (LLM structures it)
POST /api/case/{id}/engagement  append an engagement snapshot (manual)
GET  /api/case/{id}/engagement  the engagement time series + current trend metrics
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas import Engagement, SocialPost
from app.service import create_complaint, record_engagement
from app.trace.store import get_store

router = APIRouter(prefix="/api")


@router.post("/complaints")
async def create(post: SocialPost):
    if not (post.content or post.raw_paste):
        raise HTTPException(status_code=422, detail="post content (or raw_paste) is required")
    return await create_complaint(post)


@router.post("/case/{case_id}/engagement")
def add_engagement(case_id: str, engagement: Engagement):
    try:
        return record_engagement(case_id, engagement)
    except KeyError:
        raise HTTPException(status_code=404, detail="case not found")


@router.get("/case/{case_id}/engagement")
def engagement_series(case_id: str):
    store = get_store()
    case = store.read_case(case_id)["case"]
    if not case:
        raise HTTPException(status_code=404, detail="case not found")
    return {
        "case_id": case_id,
        "snapshots": store.list_snapshots(case_id),
        "metrics": {k: case.get(k) for k in (
            "likes", "comments", "shares", "views", "engagement_total",
            "velocity", "attention", "virality", "trending", "priority")},
    }
