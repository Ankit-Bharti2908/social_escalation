from __future__ import annotations

import asyncio

from app.config import settings
from app.graph import get_graph
from app.trace.store import get_store
from data.gen.gen_identity import generate

SAMPLE_MENTION = {
    "mention_id": "sp-skeleton",
    "source": "twitter",
    "sub_source": "twitter",
    "author_handle": "@angry_customer",
    "text": "@policybazaar my health claim 3021434 has been pending 10 days, still no update!",
    "created_at": "2026-06-13T09:30:00+00:00",
    "sentiment": "negative",
    "extracted_identifiers": [{"kind": "claim", "value": "3021434", "confidence": 0.8}],
}


def test_graph_traverses_full_topology(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "trace_db_path", str(tmp_path / "trace.db"))
    monkeypatch.setattr(settings, "identity_db_path", str(tmp_path / "identity.db"))
    monkeypatch.setattr(settings, "mcp_mode", "direct")
    monkeypatch.setattr(settings, "use_stub_llm", True)
    generate(str(tmp_path / "identity.db"), n_filler=20)
    get_store.cache_clear()
    get_graph.cache_clear()

    cfg = {"configurable": {"thread_id": "case-skel"}}
    result = asyncio.run(get_graph().ainvoke(
        {"mention": SAMPLE_MENTION, "case_id": "case-skel", "evidence": [], "iter": 0}, cfg))

    assert result["case_id"] == "case-skel"
    # real evidence accumulated via the operator.add reducer
    assert any(e.get("source_system") == "claim_service" for e in result["evidence"])

    trace = get_store().read_case("case-skel")
    nodes = [e["node"] for e in trace["events"]]
    for expected in ["triage", "identity", "regulatory", "orchestrator", "investigator",
                     "synthesizer", "critic", "judgment", "draft", "post"]:
        assert expected in nodes, f"node {expected!r} did not run; saw {nodes}"
    assert trace["case"]["status"] == "auto_posted"
