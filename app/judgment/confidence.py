"""Composite confidence (IMPLEMENTATION.md §8.1). LLM self-confidence is capped at 15% of
the total — the model does not get to mark its own homework (invariant #4)."""
from __future__ import annotations


def composite(adherence: dict, evidence: list, identity: dict, llm_conf: float = 0.7) -> dict:
    breached = adherence.get("breached_step")
    has_steps = bool(adherence.get("steps"))
    sop_cert = 1.0 if (breached and breached.get("status") == "breached") else (0.4 if has_steps else 0.0)

    if breached:
        need = [f for f in (breached.get("start_field"), breached.get("end_field")) if f]
        have = sum(1 for f in need if any(e.get("field") == f for e in evidence))
        ev_comp = (have / len(need)) if need else 0.6
    else:
        ev_comp = 0.3

    tier, verified = identity.get("tier", 0), identity.get("verified", False)
    id_cert = 1.0 if (tier == 1 and verified) else (0.7 if (tier == 2 and verified) else 0.3)
    llm = max(0.0, min(1.0, llm_conf))

    comp = 0.45 * sop_cert + 0.25 * ev_comp + 0.15 * id_cert + 0.15 * llm
    return {
        "composite": round(comp, 3),
        "sop_adherence_certainty": round(sop_cert, 3),
        "evidence_completeness": round(ev_comp, 3),
        "identity_certainty": round(id_cert, 3),
        "llm_self_confidence": round(llm, 3),
    }
