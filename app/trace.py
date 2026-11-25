"""Reconstruct + persist the agent-graph trace for a pipeline run.

After a pipeline run completes, we derive one trace event per node that executed (from the
final ``PipelineResult``) — each with that node's key output — and store them under a run.
This powers the UI's "agent graph trace with each node's output" view.
"""
from __future__ import annotations

from . import repository
from .schemas import PipelineResult, TraceEvent


def _events(result: PipelineResult) -> list[TraceEvent]:
    e = result.entry
    out = result.outcome.value
    ev: list[TraceEvent] = [
        TraceEvent(
            node="entry", status="ok",
            summary=f"Normalized {e.channel.value} entry from {e.author_handle}",
            data={"channel": e.channel.value, "author_handle": e.author_handle},
        ),
        TraceEvent(
            node="dedup",
            status="duplicate" if result.is_duplicate else "ok",
            summary="Duplicate — already ingested" if result.is_duplicate else "New entry stored",
            data={"is_duplicate": result.is_duplicate},
        ),
    ]
    if result.is_duplicate:
        return ev

    c = result.classification
    if c:
        ev.append(TraceEvent(
            node="classify", status="ok",
            summary=f"{c.classification.value} ({c.confidence:.2f})",
            data={"category": c.classification.value, "confidence": c.confidence, "reason": c.reason},
        ))
    if result.reply and out == "replied":
        ev.append(TraceEvent(node="respond", status="ok", summary="Auto-reply generated",
                             data={"message": result.reply.message[:280]}))
    if result.extraction:
        x = result.extraction
        ev.append(TraceEvent(
            node="extract", status="ok",
            summary=f"{x.product.value} · policy {x.policy_no or '—'}",
            data={"product": x.product.value, "policy_no": x.policy_no, "insurer": x.insurer_name},
        ))
    if result.resolution:
        r = result.resolution
        ev.append(TraceEvent(
            node="resolve", status="identified" if r.identified else "unresolved",
            summary=f"{'Identified' if r.identified else 'Not identified'} · conf {r.confidence:.2f} · {r.candidate_count} candidate(s)",
            data={"identified": r.identified, "confidence": r.confidence, "candidate_count": r.candidate_count},
        ))
    if result.rca:
        rr = result.rca.result
        ev.append(TraceEvent(
            node="rca", status="ok",
            summary=(rr.root_cause[:200] if rr.root_cause else "RCA produced"),
            data={"root_cause": rr.root_cause, "gap_count": len(rr.identified_gaps), "confidence": rr.confidence},
        ))
    if out == "rca_complete" and result.reply:
        ev.append(TraceEvent(
            node="rca_reply", status="ok",
            summary="Drafted a public reply (awaiting operator approval)",
            data={"message": result.reply.message[:280], "posted": result.reply.posted},
        ))
    if out == "info_requested" and result.reply:
        ev.append(TraceEvent(node="ask_details", status="ok",
                             summary="Asked the customer for identifying details",
                             data={"message": result.reply.message[:280]}))
    if out == "needs_human":
        ev.append(TraceEvent(node="human", status="pending", summary="Routed for human review", data={}))
    return ev


def record_run(run_id: str, entry_id: str, result: PipelineResult) -> None:
    repository.insert_run(run_id, entry_id, result.outcome.value)
    repository.insert_trace_events(run_id, _events(result))
