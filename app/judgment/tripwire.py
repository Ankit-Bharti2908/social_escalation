"""Risk tripwire (IMPLEMENTATION.md §8.2) — overrides toward escalation regardless of confidence.

Asymmetric by design: a wrong public reply is worse than no reply. A plain public channel does
NOT trip on its own (low-risk public cases may auto-post); it trips when combined with a tagged
partner insurer or a regulator mention, or on any of the other listed conditions.
"""
from __future__ import annotations


def risk_tripwire(state: dict, feasibility: dict | None = None, verdict: dict | None = None) -> dict:
    feasibility = feasibility if feasibility is not None else state.get("feasibility", {})
    verdict = verdict if verdict is not None else state.get("verdict", {})
    mention = state.get("mention", {})
    identity = state.get("identity", {})

    source = mention.get("source", "")
    text = (mention.get("text") or "").lower()
    idents = {i.get("kind") for i in mention.get("extracted_identifiers", [])}
    public = source in ("twitter", "facebook", "instagram", "linkedin", "youtube")

    reasons: list[str] = []
    if state.get("is_grievance"):
        reasons.append("regulated_grievance")
    if "regulator" in idents or "irdai" in text or "ombudsman" in text:
        reasons.append("names_regulator")
    if "insurer_tag" in idents:
        reasons.append("tags_partner_insurer")
    if public and ("insurer_tag" in idents or "regulator" in idents):
        reasons.append("public_high_reach")
    if verdict.get("fault") == "insurer":
        reasons.append("fault_partner_insurer")
    if not identity.get("verified"):
        reasons.append("identity_unverified")
    if feasibility.get("in_policy") is None:
        reasons.append("feasibility_inconclusive")

    return {"escalate": bool(reasons), "reasons": reasons}
