"""Critic — gap-driven adversarial validation (IMPLEMENTATION.md §4.2), the self-verification wall.

Invariant #2 is enforced in CODE here, not by trusting the LLM: every causal claim must cite
evidence_ids that actually exist in the accumulated evidence, or the claim is rejected (stripped,
never posted). Confidence is the composite (§8.1) with the LLM term capped. A verdict with no
surviving grounded claim is not grounded and the loop continues / escalates.
"""
from __future__ import annotations

from app.judgment.confidence import composite


def critique(state: dict) -> dict:
    verdict = dict(state.get("verdict", {}))
    evidence = state.get("evidence", [])
    valid_ids = {e["evidence_id"] for e in evidence}

    kept, rejected = [], []
    for c in verdict.get("causal_chain", []):
        cites = [x for x in (c.get("cites") or []) if x in valid_ids]
        if cites:
            kept.append({**c, "cites": cites})
        else:
            rejected.append(c.get("statement", ""))
    verdict["causal_chain"] = kept

    grounded = bool(kept) and bool(verdict.get("fault"))
    conf = composite(state.get("adherence", {}), evidence, state.get("identity", {}), llm_conf=0.75)
    verdict["confidence"] = conf["composite"]
    if not grounded:
        verdict["status"] = "INCONCLUSIVE"

    gaps = []
    if not kept:
        gaps.append("no_grounded_claim")
    if not verdict.get("fault"):
        gaps.append("no_fault_assigned")

    review = {
        "grounded": grounded,
        "confidence": conf["composite"],
        "components": conf,
        "gaps": gaps,
        "rejected_claims": rejected,
    }
    return {"review": review, "verdict": verdict, "confidence": conf}
