from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import pytest
from langgraph.types import Command

from app.config import settings
from data.gen.gen_identity import generate


@pytest.fixture(autouse=True)
def _seed(tmp_path, monkeypatch):
    path = str(tmp_path / "identity.db")
    generate(path, n_filler=20)
    monkeypatch.setattr(settings, "identity_db_path", path)
    monkeypatch.setattr(settings, "trace_db_path", str(tmp_path / "trace.db"))
    monkeypatch.setattr(settings, "mcp_mode", "direct")
    monkeypatch.setattr(settings, "use_stub_llm", True)


GRIEVANCE_MENTION = {
    "mention_id": "tw-grv", "source": "twitter", "sentiment": "negative",
    "text": "My cashless claim 3044120 was wrongfully denied. Escalating to @IRDAIOfficial and @HDFCERGOGI",
    "created_at": datetime.now(timezone.utc).isoformat(), "author_name": "Meena Iyer",
    "extracted_identifiers": [
        {"kind": "claim", "value": "3044120", "confidence": 0.7},
        {"kind": "regulator", "value": "irdai", "confidence": 0.9},
        {"kind": "insurer_tag", "value": "hdfcergo", "confidence": 0.6},
    ],
}


def _graph():
    from app.graph import build_graph
    from app.trace.store import get_store
    get_store.cache_clear()
    return build_graph()


def _packet(paused: dict) -> dict:
    intr = paused["__interrupt__"][0]
    return intr.value if hasattr(intr, "value") else intr["value"]


def test_grievance_opens_pauses_and_approves():
    g = _graph()
    cfg = {"configurable": {"thread_id": "grv1"}}
    paused = asyncio.run(g.ainvoke(
        {"mention": GRIEVANCE_MENTION, "case_id": "grv1", "evidence": [], "iter": 0}, cfg))
    assert "__interrupt__" in paused
    pkt = _packet(paused)
    assert pkt["case_id"] == "grv1" and pkt["is_grievance"] is True and pkt["draft"]

    final = asyncio.run(g.ainvoke(Command(resume={"action": "approve"}), cfg))
    assert final["verdict"]["status"] == "APPROVED"

    from app.trace.store import get_store
    trace = get_store().read_case("grv1")
    nodes = [e["node"] for e in trace["events"]]
    assert {"grievance_open", "hitl", "grievance_close"} <= set(nodes)
    assert trace["case"]["status"] == "grievance_closed"


def test_reviewer_reject_routes_to_close():
    g = _graph()
    cfg = {"configurable": {"thread_id": "grv2"}}
    asyncio.run(g.ainvoke(
        {"mention": GRIEVANCE_MENTION, "case_id": "grv2", "evidence": [], "iter": 0}, cfg))
    final = asyncio.run(g.ainvoke(Command(resume={"action": "reject"}), cfg))
    assert final["verdict"]["status"] == "REJECTED"

    from app.trace.store import get_store
    nodes = [e["node"] for e in get_store().read_case("grv2")["events"]]
    assert "close" in nodes and "grievance_close" in nodes


def test_reviewer_edit_is_applied():
    g = _graph()
    cfg = {"configurable": {"thread_id": "grv3"}}
    asyncio.run(g.ainvoke(
        {"mention": GRIEVANCE_MENTION, "case_id": "grv3", "evidence": [], "iter": 0}, cfg))
    final = asyncio.run(g.ainvoke(
        Command(resume={"action": "edit",
                        "edits": {"proposed_owner": "Special Cell", "draft_reply": "Custom reply"}}),
        cfg))
    assert final["verdict"]["proposed_owner"] == "Special Cell"
    assert final["verdict"]["draft_reply"] == "Custom reply"
    assert final["verdict"]["status"] == "APPROVED"
