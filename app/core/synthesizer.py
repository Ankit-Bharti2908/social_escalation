"""Synthesizer — produces the RCAVerdict with cited causal claims (IMPLEMENTATION.md §4.2).

Grounding is enforced in code regardless of model: a deterministic verdict is always derived
from the adherence report, and when OpenAI is available the LLM may rewrite the causal narrative
— but every cite it emits is filtered to evidence_ids that actually exist, and if the model fails
to ground a claim we fall back to the deterministic one. The LLM can improve wording; it can never
introduce an uncited claim.
"""
from __future__ import annotations

import json

from pydantic import BaseModel

from app.config import settings
from app.llm.structured import call_structured
from app.schemas import CausalClaim, RCAVerdict


def _evidence_by_field(evidence: list[dict]) -> dict[str, str]:
    return {e["field"]: e["evidence_id"] for e in evidence}


def deterministic_verdict(state: dict) -> RCAVerdict:
    cid = state["case_id"]
    adh = state.get("adherence", {})
    ebf = _evidence_by_field(state.get("evidence", []))
    breached = adh.get("breached_step")

    if not breached:
        return RCAVerdict(
            case_id=cid, root_cause="No SOP-step breach identified from the available evidence.",
            causal_chain=[], fault="", proposed_owner=adh.get("owner", ""),
            status="INCONCLUSIVE", is_grievance=state.get("is_grievance", False),
        )

    cites: list[str] = []
    if breached["step_id"] in ebf:
        cites.append(ebf[breached["step_id"]])
    for f in (breached.get("end_field"), breached.get("start_field")):
        if f and f in ebf and ebf[f] not in cites:
            cites.append(ebf[f])

    actor = breached["actor"]
    owner = adh.get("owner", "Operations")
    proposed = owner if actor == "PB-ops" else f"{owner} (contest with {actor})"
    claim = CausalClaim(
        statement=f"SOP step '{breached['action']}' ({actor}) breached its SLA: {breached['detail']}.",
        cites=cites, sop_step=f"{breached['sop_id']}/{breached['step_id']}",
    )
    return RCAVerdict(
        case_id=cid,
        root_cause=f"{breached['action']} was not completed within SLA ({breached['detail']}); "
                   f"responsible actor: {actor}.",
        causal_chain=[claim], fault=actor, proposed_owner=proposed,
        confidence=0.0, status="DRAFT", is_grievance=state.get("is_grievance", False),
    )


# ── optional LLM synthesis (grounding still enforced in code) ─────────────────
class _ClaimWire(BaseModel):
    statement: str
    cites: list[str]
    sop_step: str


class _VerdictWire(BaseModel):
    root_cause: str
    causal_chain: list[_ClaimWire]
    fault: str
    proposed_owner: str


_SYNTH_SYS = (
    "You are an RCA synthesizer for an insurance escalation system. Using the adherence report "
    "(the first breached SOP step) and the evidence list, write the causal chain that explains the "
    "root cause and assign fault to the breached step's actor (PB-ops, insurer, customer, or "
    "external). RULES: every causal claim MUST cite one or more evidence_id values copied EXACTLY "
    "from the provided evidence list; never invent an evidence_id; keep claims terse and factual."
)


async def _llm_verdict(state: dict, fallback: RCAVerdict) -> RCAVerdict:
    evidence = state.get("evidence", [])
    digest = [{"evidence_id": e["evidence_id"], "field": e["field"], "value": e["value"]}
              for e in evidence]
    payload = {
        "issue_type": state.get("issue_type"), "sub_issue_type": state.get("sub_issue_type"),
        "breached_step": state.get("adherence", {}).get("breached_step"),
        "evidence": digest,
    }
    wire = await call_structured(
        _VerdictWire,
        [{"role": "system", "content": _SYNTH_SYS},
         {"role": "user", "content": json.dumps(payload, default=str)}],
        model=settings.model_reason,
    )
    valid_ids = {e["evidence_id"] for e in evidence}
    claims: list[CausalClaim] = []
    for c in wire.causal_chain:
        kept = [x for x in c.cites if x in valid_ids]
        if kept:
            claims.append(CausalClaim(statement=c.statement, cites=kept,
                                      sop_step=c.sop_step or None))
    if not claims:
        return fallback  # model failed to ground -> use the deterministic verdict
    return RCAVerdict(
        case_id=state["case_id"], root_cause=wire.root_cause or fallback.root_cause,
        causal_chain=claims, fault=wire.fault or fallback.fault,
        proposed_owner=wire.proposed_owner or fallback.proposed_owner,
        confidence=0.0, status="DRAFT", is_grievance=state.get("is_grievance", False),
    )


async def synthesize(state: dict) -> dict:
    verdict = deterministic_verdict(state)
    if settings.has_openai and verdict.causal_chain:
        try:
            verdict = await _llm_verdict(state, verdict)
        except Exception:  # noqa: BLE001 — never fail synthesis on an LLM error
            pass
    return {"verdict": verdict.model_dump(mode="json")}
