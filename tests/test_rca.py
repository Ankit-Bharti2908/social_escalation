from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import pytest

from app.config import settings
from app.core.critic import critique
from app.core.investigator import investigate
from app.core.synthesizer import deterministic_verdict
from app.judgment.adherence import check_adherence
from data.gen.gen_identity import generate
from mcp_server import services
from sop.loader import retrieve_sop


@pytest.fixture(autouse=True)
def _seed(tmp_path, monkeypatch):
    path = str(tmp_path / "identity.db")
    generate(path, n_filler=20)
    monkeypatch.setattr(settings, "identity_db_path", path)
    monkeypatch.setattr(settings, "mcp_mode", "direct")
    monkeypatch.setattr(settings, "use_stub_llm", True)


def test_adherence_finds_pb_breach_on_claim():
    sop = retrieve_sop("health", "claim_delay", "claim_intimation_delay")
    adh = check_adherence(sop, services.get_claim(claim_id="3021434"))
    b = adh["breached_step"]
    assert b and b["actor"] == "PB-ops" and b["step_id"] == "step-3"


def test_adherence_issuance_overdue_is_pb_breach():
    sop = retrieve_sop("health", "issuance", "issuance_tat")
    adh = check_adherence(sop, services.get_policy(policy_id="51574911"))  # not issued
    assert adh["breached_step"] and adh["breached_step"]["actor"] == "PB-ops"


def _state_with_evidence() -> dict:
    state = {
        "case_id": "c1",
        "mention": {"extracted_identifiers": [{"kind": "claim", "value": "3021434", "confidence": 0.8}]},
        "identity": {"customer_id": "C-1001", "tier": 1, "verified": True},
        "product": "health", "issue_type": "claim_delay", "sub_issue_type": "claim_intimation_delay",
    }
    state.update(asyncio.run(investigate(state)))
    return state


def test_synthesize_and_critique_are_grounded():
    state = _state_with_evidence()
    v = deterministic_verdict(state)
    assert v.fault == "PB-ops" and v.causal_chain and v.causal_chain[0].cites
    state["verdict"] = v.model_dump(mode="json")
    out = critique(state)
    assert out["review"]["grounded"] is True
    ids = {e["evidence_id"] for e in state["evidence"]}
    for claim in out["verdict"]["causal_chain"]:
        assert all(c in ids for c in claim["cites"])  # invariant #2


def test_critic_rejects_uncited_claim():
    state = _state_with_evidence()
    state["verdict"] = {
        "case_id": "c1", "fault": "PB-ops",
        "causal_chain": [{"statement": "fabricated", "cites": ["EV-fake-1"], "sop_step": None}],
    }
    out = critique(state)
    assert out["review"]["grounded"] is False
    assert out["verdict"]["causal_chain"] == []
    assert "EV-fake-1" in out["review"]["rejected_claims"][0] or out["review"]["rejected_claims"]


def test_graph_end_to_end_claim_case(tmp_path, monkeypatch):
    from app.graph import build_graph
    from app.trace.store import get_store

    monkeypatch.setattr(settings, "trace_db_path", str(tmp_path / "trace.db"))
    get_store.cache_clear()

    graph = build_graph()
    cfg = {"configurable": {"thread_id": "e2e"}}
    mention = {
        "mention_id": "tw1", "source": "twitter",
        "text": "my health claim 3021434 pending 10 days no update", "sentiment": "negative",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "extracted_identifiers": [{"kind": "claim", "value": "3021434", "confidence": 0.8}],
    }
    final = asyncio.run(graph.ainvoke(
        {"mention": mention, "case_id": "e2e", "evidence": [], "iter": 0}, cfg))

    assert final["identity"]["customer_id"] == "C-1001"
    assert final["verdict"]["fault"] == "PB-ops"
    assert final["review"]["grounded"] is True
    ids = {e["evidence_id"] for e in final["evidence"]}
    cited = [c for cl in final["verdict"]["causal_chain"] for c in cl["cites"]]
    assert cited and all(c in ids for c in cited)
