"""Shared helpers for the API services (collector / comment / metrics).

Each service is its own FastAPI app in its own file, but they reuse the same
API-key check and platform-routing logic from here.
"""
import os

from fastapi import HTTPException

import collect.linkedin as linkedin
import collect.twitter as twitter


def check_key(x_api_key):
    """Enforce X-API-Key only if API_KEY is set in the environment/.env."""
    required = os.environ.get("API_KEY")
    if required and x_api_key != required:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")


def collector_for(post_url, platform):
    """Pick the collector by explicit platform, else infer from the URL host."""
    p = (platform or "").lower()
    if p in ("linkedin", "li"):
        return linkedin
    if p in ("twitter", "x"):
        return twitter
    low = (post_url or "").lower()
    if "linkedin.com" in low:
        return linkedin
    if "x.com" in low or "twitter.com" in low:
        return twitter
    raise HTTPException(
        status_code=400,
        detail="Could not determine platform from post_url; pass platform explicitly.",
    )
