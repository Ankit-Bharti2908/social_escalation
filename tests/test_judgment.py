from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import pytest

from app.config import settings
from app.judgment.feasibility import check_feasibility
from app.judgment.routing import decide_route
from app.judgment.tripwire import risk_tripwire
from data.gen.gen_identity import generate


@pytest.fixture(autouse=True)
def _seed(tmp_path, monkeypatch):
    path = str(tmp_path / "identity.db")
    generate(path, n_filler=20)
    monkeypatch.setattr(settings, "identity_db_path", path)
    monkeypatch.setattr(settings, "trace_db_path", str(tmp_path / "trace.db"))
    monkeypatch.setattr(settings, "mcp_mode", "direct")
    monkeypatch.setattr(settings, "use_stub_llm", True)


def test_feasibility_wrongful_denial_blames_insurer():
    state = {"issue_type": "cashless", "facts": {"status": "denied",
             "denial_reason": "pre-existing disease waiting period",
             "ped_disclosed": 1, "ped_waiting_over": 1}}
    f = check_feasibility(state)
    assert f["in_policy"] is True and f["fault_hint"] == "insurer"


def test_feasibility_excluded_condition_not_pb_fault():
    state = {"issue_type": "cashless", "facts": {"status": "denied",
             "denial_reason": "pre-existing disease waiting period",
             "ped_disclosed": 0, "ped_waiting_over": 0}}
    f = check_feasibility(state)
    assert f["in_policy"] is False and f["fault_hint"] == "external"


def test_tripwire_fires_on_regulator():
    state = {"mention": {"source": "twitter", "text": "escalating to IRDAI",
             "extracted_identifiers": [{"kind": "regulator", "value": "irdai"},
                                       {"kind": "insurer_tag", "value": "tataaig"}]},
             "identity": {"verified": True}}
    t = risk_tripwire(state, feasibility={"in_policy": True}, verdict={"fault": "PB-ops"})
    assert t["escalate"] and "names_regulator" in t["reasons"]


def test_tripwire_clean_twitter_claim_does_not_fire():
    state = {"mention": {"source": "twitter", "text": "my claim 3021434 pending",
             "extracted_identifiers": [{"kind": "claim", "value": "3021434"}]},
             "identity": {"verified": True}, "is_grievance": False}
    t = risk_tripwire(state, feasibility={"in_policy": True}, verdict={"fault": "PB-ops"})
    assert t["escalate"] is False


def test_routing_decisions():
    base = {"mention": {"source": "twitter"}, "review": {"grounded": True},
            "confidence": {"composite": 0.95}}
    assert decide_route(base, tripwire={"escalate": False})["route"] == "auto_post"
    assert decide_route(base, tripwire={"escalate": True})["route"] == "escalate"
    ungrounded = {"mention": {"source": "email"}, "review": {"grounded": False},
                  "confidence": {"composite": 0.3}}
    assert decide_route(ungrounded, tripwire={"escalate": False})["route"] == "escalate"


def test_reinvestigate_is_capped_to_escalate():
    base = {"mention": {"source": "email"}, "review": {"grounded": True},
            "confidence": {"composite": 0.6}, "iter": settings.max_investigation_iters}
    assert decide_route(base, tripwire={"escalate": False})["route"] == "escalate"


def _run(mention: dict, case_id: str) -> dict:
    from app.graph import build_graph
    from app.trace.store import get_store
    get_store.cache_clear()
    graph = build_graph()
    return asyncio.run(graph.ainvoke(
        {"mention": mention, "case_id": case_id, "evidence": [], "iter": 0},
        {"configurable": {"thread_id": case_id}}))


def test_e2e_wrongful_denial_escalates_with_insurer_fault():
    mention = {
        "mention_id": "EML-1004", "source": "email", "sentiment": "negative",
        "text": ("My cashless request (claim 3044120) was denied at a network hospital citing a "
                 "pre-existing disease waiting period. It was disclosed and the waiting period is over."),
        "created_at": datetime.now(timezone.utc).isoformat(), "author_name": "Meena Iyer",
        "extracted_identifiers": [{"kind": "claim", "value": "3044120", "confidence": 0.7}],
    }
    final = _run(mention, "e2e-denial")
    assert final["route"] == "escalate"
    assert final["verdict"]["fault"] == "insurer"


def test_e2e_clean_claim_autoposts_with_draft():
    mention = {
        "mention_id": "tw", "source": "twitter", "sentiment": "negative",
        "text": "my health claim 3021434 pending 10 days no update",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "extracted_identifiers": [{"kind": "claim", "value": "3021434", "confidence": 0.8}],
    }
    final = _run(mention, "e2e-auto")
    assert final["route"] == "auto_post"
    assert final["verdict"]["draft_reply"]
