"""Investigator-facing tool gateway + Evidence wrapping.

Two modes (settings.mcp_mode):
  • "stdio"  — call tools over a persistent MCP subprocess session (the real boundary).
               On any transport failure it falls back to "direct" so a demo never hard-fails.
  • "direct" — call the service layer in-process (tests / CI / fallback).
Both return identical shapes, so the rest of the system is mode-agnostic.
"""
from __future__ import annotations

import json
from contextlib import AsyncExitStack
from datetime import datetime, timezone

from app.config import settings
from app.schemas import Evidence
from mcp_server import services

_DIRECT = {
    "get_policy": services.get_policy,
    "get_claim": services.get_claim,
    "search_tickets": services.search_tickets,
    "get_comms": services.get_comms,
    "retrieve_sop": lambda **kw: services.retrieve_sop(**kw) or {},
}


def _coerce(result):
    # MCP via langchain returns a list of content blocks: [{"type":"text","text":"<json>"}].
    if (isinstance(result, list) and result
            and all(isinstance(b, dict) and b.get("type") == "text" and "text" in b
                    for b in result)):
        text = "".join(b["text"] for b in result)
        try:
            return json.loads(text)
        except (ValueError, TypeError):
            return text
    if isinstance(result, (dict, list)):
        return result
    if isinstance(result, str):
        try:
            return json.loads(result)
        except (ValueError, TypeError):
            return result
    content = getattr(result, "content", None)
    if isinstance(content, str):
        try:
            return json.loads(content)
        except (ValueError, TypeError):
            return content
    return result


class ToolGateway:
    def __init__(self, mode: str | None = None):
        self.mode = mode or settings.mcp_mode
        self._stack: AsyncExitStack | None = None
        self._tools: dict | None = None

    async def start(self) -> "ToolGateway":
        if self.mode != "stdio" or self._tools is not None:
            return self
        try:
            from langchain_mcp_adapters.tools import load_mcp_tools

            from app.mcp_client.session import get_mcp_client

            self._stack = AsyncExitStack()
            session = await self._stack.enter_async_context(
                get_mcp_client().session("escalation"))
            tools = await load_mcp_tools(session)
            self._tools = {t.name: t for t in tools}
        except Exception:  # noqa: BLE001 — never let a transport hiccup break the demo
            await self._safe_close()
            self.mode = "direct"
            self._tools = None
        return self

    async def call(self, name: str, **kwargs):
        if self.mode == "stdio":
            try:
                await self.start()
                if self._tools and name in self._tools:
                    return _coerce(await self._tools[name].ainvoke(kwargs))
            except Exception:  # noqa: BLE001
                self.mode = "direct"
        return _DIRECT[name](**kwargs)

    async def _safe_close(self):
        if self._stack is not None:
            try:
                await self._stack.aclose()
            except Exception:  # noqa: BLE001
                pass
            self._stack = None

    async def close(self):
        await self._safe_close()
        self._tools = None

    async def __aenter__(self):
        return await self.start()

    async def __aexit__(self, *exc):
        await self.close()


# Process-wide gateway opened once by the FastAPI lifespan (so the MCP subprocess session is
# shared, not re-handshaked per case). None in tests/CLI -> investigate() opens a per-call one.
_SHARED: "ToolGateway | None" = None


def set_shared_gateway(gw: "ToolGateway | None") -> None:
    global _SHARED
    _SHARED = gw


def shared_gateway() -> "ToolGateway | None":
    return _SHARED


def make_evidence(
    source_system: str,
    key: str,
    data: dict,
    fields: list[str] | None = None,
) -> list[Evidence]:
    """Wrap selected fields of a tool result as citable Evidence objects."""
    now = datetime.now(timezone.utc)
    out: list[Evidence] = []
    for f in (fields if fields is not None else list(data.keys())):
        if f.endswith("_json"):
            continue
        v = data.get(f)
        if v is None:
            continue
        val = json.dumps(v) if isinstance(v, (list, dict)) else str(v)
        out.append(Evidence(
            evidence_id=f"EV-{source_system}-{key}-{f}",
            source_system=source_system, field=f, value=val, fetched_at=now,
        ))
    return out
