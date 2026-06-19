"""Surface iv — per-case packet + ordered agent-trace timeline."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.service import get_case_state
from app.trace.store import get_store

router = APIRouter(prefix="/api")


@router.get("/case/{case_id}")
def case(case_id: str):
    store = get_store()
    data = store.read_case(case_id)
    if not data["case"]:
        raise HTTPException(status_code=404, detail="case not found")
    state = get_case_state(case_id)
    values = state.get("values", {})
    cluster_id = data["case"].get("cluster_id")
    cluster = store.get_cluster(cluster_id) if cluster_id else None
    return {
        "case": data["case"],
        "events": data["events"],
        "post": store.get_post(case_id),
        "snapshots": store.list_snapshots(case_id),
        "cluster": cluster,
        "cluster_size": len(store.cluster_members(cluster_id)) if cluster_id else 0,
        "verdict": values.get("verdict"),
        "evidence": values.get("evidence", []),
        "identity": values.get("identity"),
        "adherence": values.get("adherence"),
        "confidence": values.get("confidence"),
        "tripwire": values.get("tripwire"),
        "feasibility": values.get("feasibility"),
        "draft": values.get("draft"),
        "paused": state.get("paused"),
    }
