"""Source-connector integration endpoints.

Drives the standalone connector services from the main app:
- ``POST /api/connectors/scrape``  → run a scrape in the background; each post is
  fed through the full graph (``graph.run_pipeline``) so it becomes a triaged case.
- ``GET  /api/connectors/scrape/{run_id}`` → live status of that job (UI polls it).
- ``GET  /api/connectors/lookup``  → engagement (likes/comments) for one post.
- ``POST /api/connectors/reply``   → publish a reply on the post's native channel.
- ``GET  /api/connectors``         → reachability of the three services.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, BackgroundTasks, HTTPException

from .. import connector, graph
from ..schemas import (
    ConnectorStatus,
    LookupResult,
    ReplyRequest,
    ReplyResult,
    ScrapeOutcome,
    ScrapeRequest,
    ScrapeRun,
)

router = APIRouter(prefix="/connectors", tags=["connectors"])

# Live status of background scrape jobs. The API runs single-worker (the graph's
# MemorySaver already assumes this), so a module-level dict is the simplest store.
RUNS: dict[str, ScrapeRun] = {}


def _now() -> datetime:
    return datetime.now(timezone.utc)


@router.get("", response_model=list[ConnectorStatus])
def list_connectors() -> list[ConnectorStatus]:
    """Reachability of the collector / metrics / comment services."""
    return connector.health()


def _run_scrape(run_id: str, req: ScrapeRequest) -> None:
    """Background worker: scrape, then run each post through the graph."""
    run = RUNS[run_id]
    try:
        data = connector.collect(req.source, req.terms, req.max_age_minutes, req.store)
    except Exception as exc:  # collector down / scrape error
        run.status = "error"
        run.error = f"scrape failed: {exc}"
        run.finished_at = _now()
        return

    posts = data.get("posts", []) or []
    run.collected = data.get("collected", len(posts))
    for post in posts:
        try:
            result = graph.run_pipeline(connector.post_to_entry(post))
            run.ingested += 1
            run.outcomes.append(
                ScrapeOutcome(
                    entry_id=result.entry.id,
                    author=result.entry.author_name or result.entry.author_handle,
                    channel=result.entry.channel.value,
                    category=result.classification.classification.value if result.classification else None,
                    outcome=result.outcome.value,
                    url=result.entry.url,
                    duplicate=result.is_duplicate,
                )
            )
        except Exception as exc:  # one bad post must not abort the whole run
            run.outcomes.append(
                ScrapeOutcome(
                    author=post.get("author_name") or post.get("author_handle"),
                    url=post.get("post_url"),
                    error=str(exc),
                )
            )
    run.status = "done"
    run.finished_at = _now()


@router.post("/scrape", response_model=ScrapeRun, status_code=202)
def start_scrape(req: ScrapeRequest, background: BackgroundTasks) -> ScrapeRun:
    """Kick off a scrape→ingest job in the background; returns its run id."""
    run_id = uuid.uuid4().hex
    run = ScrapeRun(run_id=run_id, source=req.source, started_at=_now())
    RUNS[run_id] = run
    background.add_task(_run_scrape, run_id, req)
    return run


@router.get("/scrape/{run_id}", response_model=ScrapeRun)
def scrape_status(run_id: str) -> ScrapeRun:
    run = RUNS.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="unknown run_id")
    return run


@router.get("/lookup", response_model=LookupResult)
def lookup(post_url: str, platform: str | None = None) -> LookupResult:
    """Proxy the metrics service for a single post's engagement counts."""
    try:
        data = connector.metrics(post_url, platform)
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail=f"metrics lookup failed: {exc.response.text}")
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"metrics service unreachable: {exc}")
    return LookupResult(**data)


@router.post("/reply", response_model=ReplyResult)
def reply(req: ReplyRequest) -> ReplyResult:
    """Proxy the comment service to publish a reply on the post's channel."""
    try:
        data = connector.comment(req.post_url, req.message, req.platform)
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail=f"reply failed: {exc.response.text}")
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"comment service unreachable: {exc}")
    return ReplyResult(**data)
