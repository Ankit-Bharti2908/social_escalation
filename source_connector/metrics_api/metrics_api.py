"""Metrics API — give it a post URL, it returns that post's like + comment counts.

A standalone service (separate from the collector and comment APIs). Drives a
real browser via the saved login session in .auth/, so a collect must have been
run once to log in.

Run:
    conda activate social-surf
    uvicorn metrics_api:app --host 0.0.0.0 --port 8003
    #   docs UI:  http://localhost:8003/docs

Auth (optional): set API_KEY in .env, then send header  X-API-Key: <that value>

Endpoints:
    GET  /health                          -> liveness check
    GET  /metrics?post_url=&platform=      -> like + comment counts for one post
"""
import sys
import threading
from pathlib import Path

# Shared engine (collectors, apicommon) lives in ../shared
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "shared"))

from fastapi import FastAPI, Header, HTTPException

from apicommon import check_key, collector_for

app = FastAPI(title="Metrics API", version="1.0")

# Reading metrics drives the one shared browser session — serialize requests.
_lock = threading.Lock()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/metrics")
def metrics(post_url: str, platform: str | None = None,
            x_api_key: str | None = Header(default=None)):
    """Return the like and comment counts for a single post."""
    check_key(x_api_key)
    collector = collector_for(post_url, platform)
    if not _lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="A browser action is already running")
    try:
        return collector.metrics(post_url, headless=True)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Metrics lookup failed: {e}")
    finally:
        _lock.release()
