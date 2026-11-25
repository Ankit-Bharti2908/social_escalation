"""HTTP API for the PolicyBazaar mention tracker.

A caller hits an endpoint, the collector runs, and structured posts come back
as JSON. Read endpoints serve whatever is already stored.

Run:
    conda activate social-surf
    uvicorn api:app --host 0.0.0.0 --port 8000
    #   docs UI:  http://localhost:8000/docs

Auth (optional): set API_KEY in .env, then callers must send header
    X-API-Key: <that value>

Endpoints:
    GET  /health                 -> liveness check
    GET  /posts?category=&tagged=&limit=   -> stored posts (JSON)
    GET  /reviews                -> stored customer-review posts (JSON)
    POST /collect                -> run the scraper now, return fresh posts (JSON)
         body (all optional): {"terms": ["policybazaar review"],
                               "max_age_minutes": 60, "store": true}

The comment and metrics features live in their own services:
    comment_api.py   POST /comment    (post_url + message -> comments on the post)
    metrics_api.py   GET  /metrics    (post_url -> like + comment counts)

Each post object:
    platform, author_name, author_handle, author_url, followers, post_url,
    posted_at, text, pb_tagged, pb_mentioned, category, sentiment,
    likes, comments, shares, attachments[], hashtags, collected_at
"""
import json
import os
import sys
import threading
from pathlib import Path

# Shared engine (collectors, extract, store) lives in ../shared
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "shared"))

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

import collect.linkedin as linkedin
import collect.twitter as twitter
import extract
import store

app = FastAPI(title="Social Media Surfing API", version="1.0")

# Only one scrape at a time — they share one browser session.
_collect_lock = threading.Lock()


def _check_key(x_api_key):
    required = os.environ.get("API_KEY")
    if required and x_api_key != required:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")


class CollectRequest(BaseModel):
    source: str = "linkedin"              # "linkedin" or "twitter"
    terms: list[str] | None = None        # search phrases; default = .env SEARCH_TERMS
    max_age_minutes: int | None = None    # recency filter; default = .env MAX_AGE_MINUTES
    category: str | None = None           # only return this category (review/hiring/analysis/other)
    store: bool = True                    # also persist to the DB (stores ALL categories)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/collect/stream")
def collect_stream(req: CollectRequest, x_api_key: str | None = Header(default=None)):
    """Stream posts as NDJSON (one JSON object per line) as they're scraped.

    Each line is a structured+classified post; a final line is a summary.
    The connection stays alive and data trickles in, so no big wait / timeout.
    """
    _check_key(x_api_key)
    if not _collect_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="A collection is already running")

    collector = twitter if req.source.lower() == "twitter" else linkedin

    def gen():
        count = stored = 0
        try:
            for raw in collector.stream(terms=req.terms or None,
                                         max_age=req.max_age_minutes):
                post = extract.structure(raw)
                if req.store:
                    ins, _ = store.save_posts([post])
                    stored += ins
                # Send all categories by default; filter only if a specific
                # category (not "all") was requested.
                if req.category and req.category.lower() != "all":
                    if post.get("category") != req.category:
                        continue
                count += 1
                yield json.dumps(post, ensure_ascii=False) + "\n"
            yield json.dumps({"done": True, "returned": count, "stored": stored}) + "\n"
        except Exception as e:
            yield json.dumps({"error": str(e)}) + "\n"
        finally:
            _collect_lock.release()

    return StreamingResponse(gen(), media_type="application/x-ndjson")


@app.get("/posts")
def get_posts(category: str | None = None, tagged: bool = False,
              limit: int = 100, x_api_key: str | None = Header(default=None)):
    _check_key(x_api_key)
    if tagged:
        rows = store.tagged_only()
    elif category:
        rows = [p for p in store.all_posts() if p.get("category") == category]
    else:
        rows = store.all_posts()
    return {"count": len(rows[:limit]), "posts": rows[:limit]}


@app.get("/reviews")
def get_reviews(limit: int = 100, x_api_key: str | None = Header(default=None)):
    _check_key(x_api_key)
    rows = store.reviews_only()[:limit]
    return {"count": len(rows), "posts": rows}


@app.post("/collect")
def collect_now(req: CollectRequest, x_api_key: str | None = Header(default=None)):
    _check_key(x_api_key)
    if not _collect_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="A collection is already running")
    try:
        # Pick the source collector. None -> collector uses its .env default,
        # so omitting a field no longer inherits a previous request's value.
        collector = twitter if req.source.lower() == "twitter" else linkedin
        raw = collector.run(
            terms=req.terms or None,
            max_age=req.max_age_minutes,
            headless=True,
        )
        posts = extract.structure_many(raw)       # add tags/sentiment/category/etc.
        result = {"inserted": 0, "skipped": 0}
        if req.store:
            # Always store everything we scraped (full record in the DB)...
            ins, skip = store.save_posts(posts)
            result.update(inserted=ins, skipped=skip)
        # Return everything by default. Only filter when a specific category
        # (other than "all") is explicitly requested.
        if req.category and req.category.lower() != "all":
            returned = [p for p in posts if p.get("category") == req.category]
        else:
            returned = posts
        return {"count": len(returned), "collected": len(posts), **result, "posts": returned}
    except Exception as e:  # surface scrape/login errors as JSON, not a 500 dump
        raise HTTPException(status_code=502, detail=f"Collection failed: {e}")
    finally:
        _collect_lock.release()
