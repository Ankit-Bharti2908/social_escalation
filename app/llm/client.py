"""OpenAI client factories (sync + async), honouring an optional base_url.

Setting OPENAI_BASE_URL makes Azure / any OpenAI-compatible gateway a config swap.
"""
from __future__ import annotations

from functools import lru_cache

from openai import AsyncOpenAI, OpenAI

from app.config import settings


def _kwargs() -> dict:
    kw: dict = {"api_key": settings.openai_api_key or "sk-not-set"}
    if settings.openai_base_url:
        kw["base_url"] = settings.openai_base_url
    return kw


@lru_cache(maxsize=1)
def get_sync_client() -> OpenAI:
    return OpenAI(**_kwargs())


@lru_cache(maxsize=1)
def get_async_client() -> AsyncOpenAI:
    return AsyncOpenAI(**_kwargs())
