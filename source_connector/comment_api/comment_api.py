"""Comment API — give it a post URL + a message, it comments on that post.

A standalone service (separate from the collector and metrics APIs). Drives a
real browser via the saved login session in .auth/, so a collect must have been
run once to log in.

Run:
    conda activate social-surf
    uvicorn comment_api:app --host 0.0.0.0 --port 8002
    #   docs UI:  http://localhost:8002/docs

Auth (optional): set API_KEY in .env, then send header  X-API-Key: <that value>

Endpoints:
    GET  /health                 -> liveness check
    POST /comment                -> post a comment/reply on a given post
         body: {"post_url": "https://...", "message": "your comment",
                "platform": "linkedin"}   # platform optional, inferred from URL
"""
import sys
import threading
from pathlib import Path

# Shared engine (collectors, apicommon) lives in ../shared
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "shared"))

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

from apicommon import check_key, collector_for

app = FastAPI(title="Comment API", version="1.0")

# Commenting drives the one shared browser session — serialize requests.
_lock = threading.Lock()


class CommentRequest(BaseModel):
    post_url: str                         # permalink of the post to comment on
    message: str                          # the comment text to publish
    platform: str | None = None           # "linkedin"/"twitter"; inferred from URL if omitted


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/comment")
def comment(req: CommentRequest, x_api_key: str | None = Header(default=None)):
    """Publish `message` as a comment/reply on the post at `post_url`."""
    check_key(x_api_key)
    collector = collector_for(req.post_url, req.platform)
    if not _lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="A browser action is already running")
    try:
        return collector.comment(req.post_url, req.message, headless=True)
    except Exception as e:  # surface login/selector failures as JSON, not a 500
        raise HTTPException(status_code=502, detail=f"Comment failed: {e}")
    finally:
        _lock.release()
