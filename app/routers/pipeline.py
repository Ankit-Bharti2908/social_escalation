"""Run the full orchestration pipeline for one inbound entry."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from .. import graph
from ..schemas import EntryIn, PipelineResult

router = APIRouter(prefix="/pipeline", tags=["pipeline"])


@router.post("", response_model=PipelineResult)
def run(payload: EntryIn) -> PipelineResult:
    """Ingest one entry and run it through entry → dedup → classify → route."""
    try:
        return graph.run_pipeline(payload)
    except Exception as exc:  # LLM/config errors surface as a clear 502
        raise HTTPException(status_code=502, detail=f"pipeline failed: {exc}")
