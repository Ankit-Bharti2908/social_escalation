"""FastAPI dependencies — the trace store singleton (graph + checkpointer + MCP gateway are
process-wide singletons created in the lifespan)."""
from __future__ import annotations

from app.trace.store import TraceStore, get_store


def store() -> TraceStore:
    return get_store()
