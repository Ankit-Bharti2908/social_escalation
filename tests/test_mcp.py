from __future__ import annotations

from app.mcp_client.tools import ToolGateway, make_evidence
from mcp_server import services


async def test_gateway_direct_mode():
    gw = ToolGateway("direct")
    claim = await gw.call("get_claim", claim_id="3021434")
    assert claim["status"] == "pending"
    sop = await gw.call("retrieve_sop", product="health", issue_type="claim_delay",
                        sub_issue_type="claim_intimation_delay")
    assert sop["sop_id"] == "health-claims-intimation"


def test_make_evidence_ids_and_values():
    claim = services.get_claim(claim_id="3021434")
    evs = make_evidence("claim_service", "3021434", claim,
                        fields=["status", "docs_received_date", "intimation_forwarded_date"])
    ids = {e.evidence_id for e in evs}
    assert "EV-claim_service-3021434-intimation_forwarded_date" in ids
    assert all(e.value for e in evs)


async def test_mcp_stdio_server_exposes_tools():
    """Proves the real MCP subprocess starts and serves the tool set."""
    from langchain_mcp_adapters.tools import load_mcp_tools

    from app.mcp_client.session import get_mcp_client

    async with get_mcp_client().session("escalation") as session:
        tools = await load_mcp_tools(session)
    names = {t.name for t in tools}
    assert {"get_policy", "get_claim", "search_tickets", "get_comms", "retrieve_sop"} <= names


async def test_gateway_stdio_call_engages_mcp():
    gw = ToolGateway("stdio")
    try:
        claim = await gw.call("get_claim", claim_id="3021434")
        assert gw.mode == "stdio", "MCP stdio transport should have engaged (not fallen back)"
        assert claim["status"] == "pending"
    finally:
        await gw.close()
