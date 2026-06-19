"""Feasibility grounding (IMPLEMENTATION.md §5.5).

Before blaming PB, check the customer's demand against policy terms: is the claimed coverage
actually in-policy? A denial for an explicitly excluded condition is NOT a PB breach (fault is
external/customer). A denial citing a waiting period that is already served, or a disclosed
pre-existing disease, is a *wrongful* denial (fault insurer). This stops the agent siding with
every angry customer — it adjudicates, including against the customer when the policy says so.
"""
from __future__ import annotations


def _truthy(v) -> bool:
    return str(v) in ("1", "True", "true")


def check_feasibility(state: dict) -> dict:
    facts = state.get("facts", {})
    issue = state.get("issue_type")
    denial = facts.get("denial_reason")
    denied = facts.get("status") == "denied" or issue == "claim_denial" or bool(denial)

    if not denied:
        return {"in_policy": True, "fault_hint": None,
                "rationale": "Service/TAT issue — claim validity is not in question."}

    reason = str(denial or "").lower()
    if "pre-existing" in reason or "ped" in reason or "waiting" in reason:
        if _truthy(facts.get("ped_disclosed")) and _truthy(facts.get("ped_waiting_over")):
            return {"in_policy": True, "fault_hint": "insurer",
                    "rationale": "Denial cites a PED/waiting period, but the PED was disclosed and "
                                 "the waiting period is over — the denial appears wrongful."}
        return {"in_policy": False, "fault_hint": "external",
                "rationale": "Denial cites an applicable pre-existing-disease waiting period."}

    return {"in_policy": None, "fault_hint": None,
            "rationale": f"Denial reason ({denial}) needs manual feasibility review."}
