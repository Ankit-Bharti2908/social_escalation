"""Surface i — HITL reviewer console. GET the paused packet, POST a decision to resume.

Resume is keyed by thread_id=case_id against the shared checkpointer; this is why it works
across two separate HTTP requests (single-worker process).
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.service import case_is_paused, get_case_state, resume_case

router = APIRouter(prefix="/api")


class ReviewDecision(BaseModel):
    action: str  # approve | edit | reject
    edits: dict | None = None


@router.get("/review/{case_id}")
def get_review(case_id: str):
    state = get_case_state(case_id)
    if not state["values"]:
        raise HTTPException(status_code=404, detail="case not found")
    return {"case_id": case_id, "paused": state["paused"],
            "packet": state["interrupt"], "values": state["values"]}


@router.post("/review/{case_id}")
async def post_review(case_id: str, decision: ReviewDecision):
    if decision.action not in ("approve", "edit", "reject"):
        raise HTTPException(status_code=422, detail="action must be approve|edit|reject")
    if not case_is_paused(case_id):
        raise HTTPException(status_code=409, detail="case is not awaiting review")
    final = await resume_case(case_id, {"action": decision.action, "edits": decision.edits or {}})
    verdict = final.get("verdict", {})
    return {"case_id": case_id, "status": verdict.get("status"),
            "route": final.get("route"), "verdict": verdict}
