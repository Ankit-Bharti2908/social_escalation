"""Regulatory fork + HITL helpers (IMPLEMENTATION.md §3.4, §8.5).

grievance_open/close are symmetric: every opened grievance must converge through close
(SLA reconciliation) before END — enforced by graph topology (invariant #3), not by hoping
the LLM remembers. The HITL packet + decision helpers are shared by the graph node and the
FastAPI review endpoints so resume logic lives in one place.
"""
from __future__ import annotations

GRIEVANCE_SLA_HOURS = 360  # 15 days


def detect_grievance(state: dict) -> bool:
    mention = state.get("mention", {})
    text = (mention.get("text") or "").lower()
    idents = {i.get("kind") for i in mention.get("extracted_identifiers", [])}
    return bool(
        state.get("issue_type") == "claim_denial"
        or state.get("sub_issue_type") == "grievance_repudiation"
        or "regulator" in idents
        or "irdai" in text or "ombudsman" in text
        or "repudiat" in text or "wrongful" in text
    )


def open_grievance(case_id: str) -> dict:
    return {"grievance_id": f"GRV-{case_id}", "sla_hours": GRIEVANCE_SLA_HOURS}


def build_hitl_packet(state: dict, draft: str = "") -> dict:
    v = state.get("verdict", {})
    return {
        "case_id": state.get("case_id"),
        "mention": state.get("mention", {}),
        "identity": state.get("identity", {}),
        "verdict": v,
        "evidence": state.get("evidence", []),
        "confidence": state.get("confidence", {}),
        "tripwire": state.get("tripwire", {}),
        "feasibility": state.get("feasibility", {}),
        "draft": draft or v.get("draft_reply", ""),
        "route": state.get("route"),
        "is_grievance": state.get("is_grievance", False),
        "grievance_id": state.get("grievance_id"),
    }


def apply_decision(verdict: dict, decision: dict) -> tuple[dict, str]:
    """Apply a reviewer decision {action: approve|edit|reject, edits?} to the verdict."""
    decision = decision or {}
    action = decision.get("action", "approve")
    edits = decision.get("edits") or {}
    v = dict(verdict)
    for k in ("root_cause", "fault", "proposed_owner", "draft_reply"):
        if edits.get(k) is not None:
            v[k] = edits[k]
    v["status"] = {"approve": "APPROVED", "edit": "APPROVED", "reject": "REJECTED"}.get(action, "APPROVED")
    return v, action
