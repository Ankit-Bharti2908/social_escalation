"""HTTP client for the standalone source-connector services.

The connector (see ``source_connector/``) runs as three separate FastAPI
processes — collector (scrape), metrics (post lookup) and comment (reply on a
channel). We reach them over HTTP, mirroring the small ``httpx`` helper style of
:mod:`app.sources`. A configured ``connector_api_key`` is sent as ``X-API-Key``.

``post_to_entry`` maps one scraped record to the matching channel payload so it
can flow through the existing graph via :func:`app.schemas.normalize` unchanged.
"""
from __future__ import annotations

import httpx

from .config import settings
from .schemas import ConnectorStatus, EntryIn, LinkedInEntryIn, XEntryIn


def _headers() -> dict:
    headers = {"Content-Type": "application/json"}
    if settings.connector_api_key:
        headers["X-API-Key"] = settings.connector_api_key
    return headers


# --------------------------------------------------------------------------- #
# Service calls                                                                #
# --------------------------------------------------------------------------- #
def collect(source: str, terms: list[str] | None, max_age_minutes: int | None, store: bool = True) -> dict:
    """Run a scrape on the collector service and return its JSON envelope."""
    payload: dict = {"source": source, "store": store}
    if terms:
        payload["terms"] = terms
    if max_age_minutes is not None:
        payload["max_age_minutes"] = max_age_minutes
    r = httpx.post(
        f"{settings.connector_collector_url}/collect",
        headers=_headers(),
        json=payload,
        timeout=settings.connector_http_timeout,
    )
    r.raise_for_status()
    return r.json()


def metrics(post_url: str, platform: str | None = None) -> dict:
    """Look up like/comment counts for a single post."""
    params: dict = {"post_url": post_url}
    if platform:
        params["platform"] = platform
    r = httpx.get(
        f"{settings.connector_metrics_url}/metrics",
        headers=_headers(),
        params=params,
        timeout=settings.connector_http_timeout,
    )
    r.raise_for_status()
    return r.json()


def comment(post_url: str, message: str, platform: str | None = None) -> dict:
    """Publish a reply/comment on a post via the comment service."""
    payload: dict = {"post_url": post_url, "message": message}
    if platform:
        payload["platform"] = platform
    r = httpx.post(
        f"{settings.connector_comment_url}/comment",
        headers=_headers(),
        json=payload,
        timeout=settings.connector_http_timeout,
    )
    r.raise_for_status()
    return r.json()


_SERVICES = (
    ("collector", "connector_collector_url"),
    ("metrics", "connector_metrics_url"),
    ("comment", "connector_comment_url"),
)


def health() -> list[ConnectorStatus]:
    """Ping each service's /health; never raises — reports reachability."""
    out: list[ConnectorStatus] = []
    for name, attr in _SERVICES:
        url = getattr(settings, attr)
        reachable, detail = False, ""
        try:
            r = httpx.get(f"{url}/health", timeout=5.0)
            reachable = r.status_code == 200
            detail = "ok" if reachable else f"HTTP {r.status_code}"
        except Exception as exc:  # connection refused / timeout / DNS
            detail = type(exc).__name__
        out.append(ConnectorStatus(name=name, url=url, reachable=reachable, detail=detail))
    return out


# --------------------------------------------------------------------------- #
# Mapping: scraped record -> channel payload                                   #
# --------------------------------------------------------------------------- #
def post_to_entry(post: dict) -> EntryIn:
    """Convert one collector record into the matching inbound channel payload.

    The collector emits a uniform record with a ``platform`` discriminator.
    LinkedIn records line up 1:1 with :class:`LinkedInEntryIn`; Twitter/X records
    are remapped onto :class:`XEntryIn` (``comments``→``replies``,
    ``shares``→``reposts``, ``post_url``→``tweet_url``).
    """
    platform = (post.get("platform") or "").lower()
    if platform in ("twitter", "x"):
        return XEntryIn(
            handle=post.get("author_handle") or post.get("author_name") or "unknown",
            author_name=post.get("author_name"),
            text=post.get("text") or "",
            tweet_id=post.get("id"),
            tweet_url=post.get("post_url"),
            followers=post.get("followers"),
            likes=post.get("likes") or 0,
            reposts=post.get("shares") or 0,
            replies=post.get("comments") or 0,
        )
    # Default to LinkedIn — its schema mirrors the collector record verbatim.
    return LinkedInEntryIn(
        id=post.get("id"),
        author_name=post.get("author_name") or "unknown",
        author_handle=post.get("author_handle"),
        author_url=post.get("author_url"),
        followers=post.get("followers"),
        post_url=post.get("post_url"),
        posted_at=post.get("posted_at"),
        text=post.get("text") or "",
        pb_mention_type=post.get("pb_mention_type"),
        pb_tagged=post.get("pb_tagged") or 0,
        pb_mentioned=post.get("pb_mentioned") or 0,
        category=post.get("category"),
        sentiment=post.get("sentiment"),
        likes=post.get("likes") or 0,
        comments=post.get("comments") or 0,
        shares=post.get("shares") or 0,
        attachments=post.get("attachments") or [],
        hashtags=post.get("hashtags"),
        collected_at=post.get("collected_at"),
    )
