"""Three-way routing (IMPLEMENTATION.md §8.3) + channel posture (§8.4).

Asymmetric toward escalation: tripwire OR ungrounded -> escalate; else high confidence ->
auto_post; mid -> re_investigate (bounded by the iter cap, else escalate); low -> escalate.
"""
from __future__ import annotations

from app.config import settings


def channel_posture(source: str) -> str:
    if source in ("mobile_app", "ios_app", "google_business", "trustpilot"):
        return "acknowledge_and_request"  # high workable, ~0% hard-ID; never silent-resolve
    if source == "twitter":
        return "public_review_if_risky"   # public; mandatory review when it tags insurers/IRDAI
    if source == "email":
        return "private_direct"
    return "default"


def decide_route(state: dict, feasibility=None, verdict=None, tripwire=None) -> dict:
    verdict = verdict if verdict is not None else state.get("verdict", {})
    tripwire = tripwire if tripwire is not None else state.get("tripwire", {})
    review = state.get("review", {})
    conf = state.get("confidence", {}).get("composite", review.get("confidence", 0.0))
    grounded = review.get("grounded", False)
    it = state.get("iter", 0)

    if tripwire.get("escalate") or not grounded:
        route = "escalate"
    elif conf >= settings.confidence_threshold:
        route = "auto_post"
    elif conf >= 0.5:
        route = "re_investigate"
    else:
        route = "escalate"

    # Loop guard: once the investigation budget is spent, never bounce back — escalate.
    if route == "re_investigate" and it >= settings.max_investigation_iters:
        route = "escalate"

    return {"route": route, "posture": channel_posture(state.get("mention", {}).get("source", "")),
            "confidence": conf}
