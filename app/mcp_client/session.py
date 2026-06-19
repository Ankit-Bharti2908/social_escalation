"""MCP client connection config. The investigator reaches the SOP + RCA tools over a stdio
subprocess running mcp_server.server (the contract boundary the production HTTP adapter will
replace). Open the session ONCE (FastAPI lifespan / runner) — never per call.
"""
from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def server_connections() -> dict:
    return {
        "escalation": {
            "transport": "stdio",
            "command": sys.executable,
            "args": ["-m", "mcp_server.server"],
            "cwd": str(PROJECT_ROOT),
            "env": {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
        }
    }


@lru_cache(maxsize=1)
def get_mcp_client():
    from langchain_mcp_adapters.client import MultiServerMCPClient

    return MultiServerMCPClient(server_connections())
