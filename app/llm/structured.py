"""Structured-output wrapper around OpenAI.

`call_structured(Schema, messages)` returns a validated Pydantic instance. Use
LLM-boundary ("wire") models here: all-required, enums as str-enums, and NO numeric
range constraints (OpenAI strict json_schema rejects minimum/maximum) — clamp/validate
ranges after parsing in the caller.

Offline / CI / demo: when USE_STUB_LLM or no API key is set, a registered stub for the
schema is returned instead, so the deterministic spine and seeded demo run without network.
"""
from __future__ import annotations

from typing import Callable, Type, TypeVar

from pydantic import BaseModel

from app.config import settings
from app.llm.client import get_async_client

T = TypeVar("T", bound=BaseModel)

# schema class -> fn(messages) -> instance
_STUBS: dict[type, Callable[[list[dict]], BaseModel]] = {}


def register_stub(schema: type, fn: Callable[[list[dict]], BaseModel]) -> None:
    _STUBS[schema] = fn


class LLMUnavailable(RuntimeError):
    pass


async def _parse(client, **kw):
    # `parse()` lived under .beta for much of the 1.x line; tolerate both placements.
    try:
        return await client.beta.chat.completions.parse(**kw)
    except AttributeError:
        return await client.chat.completions.parse(**kw)


async def call_structured(
    schema: Type[T],
    messages: list[dict],
    *,
    model: str | None = None,
    temperature: float = 0.0,
    max_retries: int = 1,
) -> T:
    if not settings.has_openai:
        stub = _STUBS.get(schema)
        if stub is not None:
            return stub(messages)  # type: ignore[return-value]
        raise LLMUnavailable(
            f"No OpenAI key (or USE_STUB_LLM) and no stub registered for "
            f"{schema.__name__}. Set OPENAI_API_KEY or register_stub(...)."
        )

    client = get_async_client()
    mdl = model or settings.model_reason
    last_err: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            completion = await _parse(
                client, model=mdl, messages=messages,
                response_format=schema, temperature=temperature,
            )
            parsed = completion.choices[0].message.parsed
            if parsed is None:
                raise ValueError("model returned no parseable content (possible refusal)")
            return parsed
        except Exception as e:  # noqa: BLE001 — retry once with the error fed back
            last_err = e
            if attempt < max_retries:
                messages = messages + [{
                    "role": "user",
                    "content": f"Your previous reply failed validation: {e}. "
                               f"Return ONLY valid JSON matching the schema.",
                }]
                continue
            raise
    assert last_err is not None
    raise last_err
