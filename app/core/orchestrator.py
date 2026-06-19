"""Orchestrator — decides the next investigative step (IMPLEMENTATION.md §4.2).

For this PoC the investigation set is determined by the issue's SOP (its steps declare exactly
which claim/policy fields are needed), so the orchestrator is deterministic: it directs the
investigator to gather the standard evidence set on the first pass, and on a critic-driven
re-entry it records the gaps. It never writes the public reply.
"""
from __future__ import annotations


def orchestrate(state: dict) -> dict:
    gaps = state.get("gaps") or []
    if state.get("sop"):
        # already gathered once; the loop is being re-entered to chase gaps
        return {"gaps": gaps}
    return {}


def plan_summary(state: dict) -> str:
    if state.get("sop"):
        gaps = state.get("gaps") or []
        return f"re-investigate: {', '.join(gaps) or 'recheck evidence'}"
    return f"gather SOP + claim + policy + history for {state.get('issue_type')}/{state.get('sub_issue_type')}"
