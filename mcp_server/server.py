"""MCP server exposing SOP resources + the 4 read-only RCA tools.

Run standalone:  uv run python -m mcp_server.server   (stdio transport)
The LangGraph investigator connects as an MCP client (app/mcp_client). All tools are
read-only — capability isolation means nothing here can post or mutate (§9.3).
"""
from __future__ import annotations

import json

from mcp.server.fastmcp import FastMCP

from mcp_server import services

mcp = FastMCP("escalation-tools")


def _n(v: str) -> str | None:
    return v or None


def _json(x) -> str:
    # Return a single JSON string so the MCP result is always ONE text block (FastMCP would
    # otherwise split a list return into one block per item). The client re-parses it.
    return json.dumps(x, ensure_ascii=False, default=str)


@mcp.tool()
def get_policy(policy_id: str = "", customer_id: str = "") -> str:
    """Policy terms, dates, status, exclusions — by policy_id (or application id) or customer_id."""
    return _json(services.get_policy(_n(policy_id), _n(customer_id)))


@mcp.tool()
def get_claim(claim_id: str = "", policy_id: str = "", customer_id: str = "") -> str:
    """Claim status + timeline (intimation / docs_received / forwarded / insurer_ack / settlement)."""
    return _json(services.get_claim(_n(claim_id), _n(policy_id), _n(customer_id)))


@mcp.tool()
def search_tickets(customer_id: str) -> str:
    """Prior tickets across channels for a customer."""
    return _json(services.search_tickets(customer_id))


@mcp.tool()
def get_comms(customer_id: str = "", case_ref: str = "") -> str:
    """Email/call communication log for a customer or case."""
    return _json(services.get_comms(_n(customer_id), _n(case_ref)))


@mcp.tool()
def retrieve_sop(product: str, issue_type: str, sub_issue_type: str = "") -> str:
    """Deterministic SOP lookup by (product, issue_type, sub_issue_type) — no RAG."""
    return _json(services.retrieve_sop(product, issue_type, _n(sub_issue_type)) or {})


@mcp.resource("sop://{issue_type}/{sub_issue_type}")
def sop_resource(issue_type: str, sub_issue_type: str) -> str:
    """SOP as an addressable resource, keyed by issue/sub-issue."""
    return json.dumps(services.retrieve_sop("health", issue_type, _n(sub_issue_type)) or {})


if __name__ == "__main__":
    mcp.run()
