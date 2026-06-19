"""TraceEvent — one structured, append-only record per node action.

The trace store is a PROJECTION, not source of truth: state -> events only, never the
reverse. LangGraph's checkpointer remains authoritative for control flow.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# event kinds: decision | tool_call | tool_result | iteration | interrupt | resume | error | info
@dataclass
class TraceEvent:
    case_id: str
    node: str
    phase: str
    kind: str
    summary: str = ""
    data: dict = field(default_factory=dict)
    evidence_ids: list = field(default_factory=list)
    iter: int = 0
    latency_ms: int | None = None
    model: str | None = None
    tokens: int | None = None
    ts: str = field(default_factory=now_iso)
    event_id: str = field(default_factory=lambda: f"ev_{uuid.uuid4().hex[:12]}")
