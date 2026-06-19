"""LangGraph state (IMPLEMENTATION.md §6.2 + this build's additions).

`evidence` accumulates across investigator turns via operator.add — do not change
that reducer; it is how the bounded-autonomy loop retains gathered facts durably.
`total=False` lets every node return a partial update.
"""
from __future__ import annotations

import operator
from typing import Annotated, TypedDict


class AgentState(TypedDict, total=False):
    # ingestion / triage
    mention: dict
    case_id: str
    triage: dict
    product: str
    issue_type: str
    sub_issue_type: str

    # identity
    identity: dict
    awaiting_identifier: bool
    requested_identifier_kind: str | None
    identifier_reply: dict  # value supplied on resume of the ask-and-rematch interrupt

    # RCA core
    evidence: Annotated[list, operator.add]  # accumulates — reducer is load-bearing
    sop: dict
    facts: dict   # merged claim+policy fields the adherence check reads
    gaps: list
    verdict: dict
    review: dict  # critic output: grounded / confidence / gaps / rejected_claims
    iter: int

    # judgment
    adherence: dict
    feasibility: dict
    confidence: dict
    tripwire: dict
    route: str  # auto_post | re_investigate | escalate
    posture: str

    # governance
    is_grievance: bool
    grievance_id: str | None
    draft: str
    review_decision: str  # approve | edit | reject (set on HITL resume)
