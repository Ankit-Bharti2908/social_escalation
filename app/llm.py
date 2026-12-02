"""LLM provider plumbing (OpenAI).

Kept small and provider-specific on purpose: agents call into here, so swapping or adding
a provider later is a localized change.
"""
from __future__ import annotations

from functools import lru_cache
from typing import TYPE_CHECKING

from .config import settings

if TYPE_CHECKING:  # only import the SDK for type checking, not at runtime
    from openai import OpenAI


@lru_cache(maxsize=1)
def get_client() -> "OpenAI":
    from openai import OpenAI

    # max_retries: an OpenAI-compatible proxy can return transient 429s (e.g. when it fans out to
    # rate-limited Azure deployments); let the SDK back off and retry rather than failing the run.
    return OpenAI(
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url or None,
        max_retries=6,
    )
