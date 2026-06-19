"""FastAPI backend for the reviewer console + dashboards.

IMPORTANT (see plan's headline risk): run with a SINGLE worker. The compiled graph and its
MemorySaver checkpointer are a process-wide singleton; HITL resume across two separate HTTP
requests works only because both hit the same in-process checkpointer. The MCP session is
opened ONCE here in the lifespan and shared by every investigation.

Run:  uv run uvicorn app.api.main:app --reload --workers 1 --port 8000
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes_analytics import router as analytics_router
from app.api.routes_case import router as case_router
from app.api.routes_classification import router as classification_router
from app.api.routes_intake import router as intake_router
from app.api.routes_ops import router as ops_router
from app.api.routes_queue import router as queue_router
from app.api.routes_resolver import router as resolver_router
from app.api.routes_review import router as review_router
from app.api.routes_trends import router as trends_router
from app.config import settings
from app.graph import get_graph
from app.mcp_client.tools import ToolGateway, set_shared_gateway


@asynccontextmanager
async def lifespan(app: FastAPI):
    # The mock CRM (systems-of-record stand-in) is required for identity resolution.
    if not Path(settings.identity_db_path).exists():
        from data.gen.gen_identity import generate
        generate()

    get_graph()  # compile once -> shared checkpointer
    gateway = ToolGateway()
    await gateway.start()
    set_shared_gateway(gateway)
    try:
        yield
    finally:
        await gateway.close()
        set_shared_gateway(None)


app = FastAPI(title="Real-time Escalation Agent", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)
for _r in (intake_router, queue_router, case_router, review_router, resolver_router,
           trends_router, analytics_router, ops_router, classification_router):
    app.include_router(_r)


@app.get("/api/health")
def health():
    return {"ok": True, "mcp_mode": settings.mcp_mode, "has_openai": settings.has_openai}
