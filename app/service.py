"""Application service layer shared by the API and CLI.

Resume works across separate HTTP requests ONLY because it is keyed by thread_id=case_id
against the single shared MemorySaver checkpointer in the (single-worker) process. The
production ingress is `create_complaint(SocialPost)`: structure → normalize → adjudicate →
track. There is no batch replay — every case enters one at a time via manual intake.
"""
from __future__ import annotations

from langgraph.types import Command

from app import tracking
from app.graph import get_graph
from app.schemas import Engagement, SocialPost
from app.spine.ingest.social_intake import analyze_post, from_social_post
from app.trace.store import emit, get_store


async def process_mention(mention: dict, case_id: str) -> dict:
    graph = get_graph()
    cfg = {"configurable": {"thread_id": case_id}}
    return await graph.ainvoke(
        {"mention": mention, "case_id": case_id, "evidence": [], "iter": 0}, cfg)


async def resume_case(case_id: str, resume_value: dict) -> dict:
    graph = get_graph()
    cfg = {"configurable": {"thread_id": case_id}}
    final = await graph.ainvoke(Command(resume=resume_value), cfg)
    # Status/route may have changed (resolved/posted) — refresh priority + trend.
    tracking.recompute_case_metrics(case_id)
    case = get_store().read_case(case_id)["case"] or {}
    if case.get("cluster_id"):
        tracking.recompute_cluster(case["cluster_id"])
    return final


def get_case_state(case_id: str) -> dict:
    """Live graph state for a case + the paused interrupt packet (if any)."""
    st = get_graph().get_state({"configurable": {"thread_id": case_id}})
    packet = None
    for task in (st.tasks or []):
        for intr in (getattr(task, "interrupts", []) or []):
            packet = intr.value
    return {"values": st.values, "next": list(st.next or []),
            "paused": bool(st.next), "interrupt": packet}


def case_is_paused(case_id: str) -> bool:
    try:
        return bool(get_graph().get_state({"configurable": {"thread_id": case_id}}).next)
    except Exception:  # noqa: BLE001
        return False


# ── production ingress ─────────────────────────────────────────────────────────
async def create_complaint(post: SocialPost) -> dict:
    """Structure a manually-entered social post, adjudicate it, and start tracking it."""
    analysis = await analyze_post(post)
    mention = from_social_post(post, analysis)
    case_id = f"{mention.source}-{mention.mention_id}"

    try:
        await process_mention(mention.model_dump(mode="json"), case_id)
    except Exception as e:  # noqa: BLE001 — never lose the intake on an adjudication error
        emit(case_id, "error", "ingest", "error", str(e)[:200])

    identifiers = [i.model_dump() for i in mention.extracted_identifiers]
    cluster_id = tracking.record_post(case_id, post, analysis, identifiers)

    case = get_store().read_case(case_id)["case"] or {}
    return {"case_id": case_id, "cluster_id": cluster_id,
            "status": case.get("status"), "priority": case.get("priority"),
            "paused": case_is_paused(case_id)}


def record_engagement(case_id: str, engagement: Engagement) -> dict:
    """Append a manual engagement snapshot and refresh virality + priority + trend."""
    store = get_store()
    if not (store.read_case(case_id)["case"]):
        raise KeyError(case_id)
    tracking.add_engagement(case_id, engagement)
    case = store.read_case(case_id)["case"] or {}
    return {"case_id": case_id, "priority": case.get("priority"),
            "virality": case.get("virality"), "trending": bool(case.get("trending")),
            "engagement_total": case.get("engagement_total")}
