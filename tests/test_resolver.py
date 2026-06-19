"""Identifier outreach + manual resolver: unit + API coverage.

A case with a name but no resolvable identifier pauses at `ask_identifier`. The reviewer can
(a) post a suggested outreach message (no resume) and (b) manually resolve an identifier to
run RCA. C-1001 ("Rahul Sharma") is a seeded customer: claim 3021434, phone 9130195075.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from langgraph.types import Command

from app.config import settings
from app.core.draft import compose_identifier_request
from app.schemas import IdentityResolution
from app.spine import identity as idmod
from data.gen.gen_identity import generate


# ── unit: compose_identifier_request (offline/deterministic) ─────────────────
@pytest.fixture(autouse=True)
def _stub_llm(monkeypatch):
    monkeypatch.setattr(settings, "use_stub_llm", True)


def test_compose_public_channel_never_asks_pii_in_clear():
    state = {"mention": {"source": "twitter"}}
    msg = asyncio.run(compose_identifier_request(state, "registered_phone", []))
    assert "direct message" in msg.lower()
    assert "publicly" in msg.lower()  # explicitly tells them not to post PII in public


def test_compose_private_channel_names_requested_kind():
    state = {"mention": {"source": "email"}}
    msg = asyncio.run(compose_identifier_request(state, "policy_last4", []))
    assert "policy" in msg.lower()
    assert msg  # non-empty deterministic base


# ── unit: manual_resolution ──────────────────────────────────────────────────
def test_manual_resolution_uses_db_match_when_present():
    db = IdentityResolution(tier=1, customer_id="C-1001", verified=True)
    out = idmod.manual_resolution("3021434", db)
    assert out.tier == 1 and out.customer_id == "C-1001" and out.verified


def test_manual_resolution_trusts_human_when_unmatched():
    out = idmod.manual_resolution("LEAD-999999", None)
    assert out.verified is True and out.tier == 2
    assert out.customer_id == "MANUAL-LEAD-999999"


# ── unit: ask_identifier packet carries channel + outreach_draft ─────────────
def _graph(tmp_path, monkeypatch):
    path = str(tmp_path / "identity.db")
    generate(path, n_filler=50)
    monkeypatch.setattr(settings, "identity_db_path", path)
    monkeypatch.setattr(settings, "trace_db_path", str(tmp_path / "trace.db"))
    monkeypatch.setattr(settings, "mcp_mode", "direct")
    from app.trace.store import get_store
    get_store.cache_clear()
    from app.graph import build_graph
    return build_graph()


_ASK_MENTION = {
    "mention_id": "app-1", "source": "mobile_app",
    "text": "Worst experience, my health claim is stuck for days, no one responds",
    "created_at": datetime.now(timezone.utc).isoformat(),
    "sentiment": "negative", "author_name": "Rahul Sharma",
}


def test_ask_identifier_packet_has_outreach(tmp_path, monkeypatch):
    g = _graph(tmp_path, monkeypatch)
    cfg = {"configurable": {"thread_id": "askc"}}
    paused = asyncio.run(g.ainvoke(
        {"mention": _ASK_MENTION, "case_id": "askc", "evidence": [], "iter": 0}, cfg))
    intr = paused["__interrupt__"][0]
    pkt = intr.value if hasattr(intr, "value") else intr["value"]
    assert pkt["kind"] == "identifier_request"
    assert pkt["channel"] == "mobile_app"
    assert pkt["outreach_draft"] and isinstance(pkt["outreach_draft"], str)


# ── API surface ──────────────────────────────────────────────────────────────
@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "identity_db_path", str(tmp_path / "identity.db"))
    monkeypatch.setattr(settings, "trace_db_path", str(tmp_path / "trace.db"))
    monkeypatch.setattr(settings, "mcp_mode", "direct")
    monkeypatch.setattr(settings, "use_stub_llm", True)
    generate(str(tmp_path / "identity.db"), n_filler=50)
    from app.graph import get_graph
    from app.trace.store import get_store
    get_store.cache_clear()
    get_graph.cache_clear()
    from app.api.main import app
    with TestClient(app) as c:
        yield c


def _ask_case(client) -> str:
    """A name-only complaint with no hard identifier -> pauses at ask_identifier."""
    r = client.post("/api/complaints", json={
        "platform": "instagram", "author_name": "Rahul Sharma", "author_handle": "@rs",
        "content": "Worst experience, my health claim is stuck for days, no one responds",
        "engagement": {"likes": 5, "comments": 1, "shares": 0, "views": 100}})
    assert r.status_code == 200
    case_id = r.json()["case_id"]
    rev = client.get(f"/api/review/{case_id}").json()
    assert rev["paused"] and rev["packet"]["kind"] == "identifier_request"
    return case_id


def test_outreach_records_but_does_not_resume(client):
    case_id = _ask_case(client)
    r = client.post(f"/api/case/{case_id}/outreach", json={"message": "Hi, please DM your phone."})
    assert r.status_code == 200 and r.json()["result"]["simulated"] is True

    # Still paused at the identifier gate.
    rev = client.get(f"/api/review/{case_id}").json()
    assert rev["paused"] and rev["packet"]["kind"] == "identifier_request"
    nodes = [e["node"] for e in client.get(f"/api/case/{case_id}").json()["events"]]
    assert "outreach" in nodes


def test_resolve_with_claim_runs_rca(client):
    case_id = _ask_case(client)
    r = client.post(f"/api/case/{case_id}/resolve",
                    json={"identifier": "3021434", "kind": "claim"})
    assert r.status_code == 200
    body = r.json()
    assert body["identity"]["customer_id"] == "C-1001" and body["identity"]["verified"]
    # Moved past the identifier gate.
    assert client.get(f"/api/case/{case_id}").json()["case"]["status"] != "awaiting_identifier"


def test_resolve_unmatched_lead_is_human_asserted(client):
    case_id = _ask_case(client)
    r = client.post(f"/api/case/{case_id}/resolve",
                    json={"identifier": "LEAD-77001", "kind": "lead"})
    assert r.status_code == 200
    assert r.json()["identity"]["customer_id"].startswith("MANUAL-")


def test_resolve_guards(client):
    case_id = _ask_case(client)
    # empty identifier -> 422 (case is paused at the gate)
    assert client.post(f"/api/case/{case_id}/resolve", json={"identifier": "  "}).status_code == 422
    # resolve it, then a second resolve must 409 (no longer at the identifier gate)
    client.post(f"/api/case/{case_id}/resolve", json={"identifier": "3021434", "kind": "claim"})
    again = client.post(f"/api/case/{case_id}/resolve", json={"identifier": "3021434"})
    assert again.status_code == 409
    assert client.post(f"/api/case/{case_id}/outreach", json={"message": "hi"}).status_code == 409
