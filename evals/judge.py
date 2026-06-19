"""LLM-as-judge (optional), paired with the SAME deterministic citation check the critic uses.

Groundedness is never decided by the LLM alone — it must also pass the mechanical check that
every cited evidence_id exists. Offline (no key) it returns the deterministic verdict only.
"""
from __future__ import annotations

import json

from pydantic import BaseModel

from app.config import settings
from app.llm.structured import call_structured


class _JudgeWire(BaseModel):
    groundedness: bool
    correctness: bool
    note: str


def _deterministic_grounded(verdict: dict, evidence: list) -> bool:
    ids = {e["evidence_id"] for e in evidence}
    chain = verdict.get("causal_chain", [])
    return bool(chain) and all(c.get("cites") and all(x in ids for x in c["cites"]) for c in chain)


async def judge(mention: dict, verdict: dict, evidence: list, expected: dict) -> dict:
    det = _deterministic_grounded(verdict, evidence)
    correct_det = verdict.get("fault") == expected.get("fault")
    if not settings.has_openai:
        return {"groundedness": det, "correctness": correct_det, "note": "deterministic", "llm": False}

    digest = [{"evidence_id": e["evidence_id"], "field": e["field"], "value": e["value"]} for e in evidence]
    sys = ("You are an evaluation judge for an RCA system. Decide groundedness (does every causal "
           "claim cite evidence_ids that exist in the list and support it?) and correctness (is the "
           "fault assignment justified by the evidence?). Be strict.")
    user = json.dumps({"complaint": mention.get("text"), "verdict": verdict,
                       "evidence": digest, "expected_fault": expected.get("fault")})
    try:
        r = await call_structured(_JudgeWire,
                                  [{"role": "system", "content": sys},
                                   {"role": "user", "content": user}],
                                  model=settings.model_reason)
        # groundedness must satisfy BOTH the LLM and the mechanical check
        return {"groundedness": bool(r.groundedness) and det, "correctness": bool(r.correctness),
                "note": r.note, "llm": True}
    except Exception as e:  # noqa: BLE001
        return {"groundedness": det, "correctness": correct_det, "note": f"judge-error: {e}", "llm": False}
