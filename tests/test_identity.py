from __future__ import annotations

import asyncio
import sqlite3
from datetime import datetime, timezone

import pytest

from app.config import settings
from app.schemas import CanonicalMention, ExtractedIdentifier, IdentityResolution
from app.spine import identity as idmod
from data.gen.gen_identity import generate


@pytest.fixture()
def db(tmp_path, monkeypatch):
    path = str(tmp_path / "identity.db")
    generate(path, n_filler=50)
    monkeypatch.setattr(settings, "identity_db_path", path)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    yield conn
    conn.close()


def _m(idents=None, name=None, handle=None, text="help") -> CanonicalMention:
    return CanonicalMention(
        mention_id="x", source="twitter", text=text, created_at=datetime.now(timezone.utc),
        author_name=name, author_handle=handle,
        extracted_identifiers=[ExtractedIdentifier(**i) for i in (idents or [])],
    )


def test_tier1_by_claim(db):
    r = idmod.resolve(_m(idents=[{"kind": "claim", "value": "3021434", "confidence": 0.8}]), db)
    assert r.tier == 1 and r.customer_id == "C-1001" and r.verified


def test_tier1_by_phone(db):
    r = idmod.resolve(_m(idents=[{"kind": "phone", "value": "9130195075", "confidence": 0.95}]), db)
    assert r.tier == 1 and r.customer_id == "C-1001"


def test_tier1_policy_and_application_id(db):
    assert idmod.resolve(
        _m(idents=[{"kind": "policy", "value": "51574426", "confidence": 0.6}]), db
    ).customer_id == "C-1001"
    # application id (policy not yet issued) resolves too
    assert idmod.resolve(
        _m(idents=[{"kind": "policy", "value": "51574911", "confidence": 0.6}]), db
    ).customer_id == "C-1003"


def test_tier2_collision_asks_never_resolves(db):
    r = idmod.resolve(_m(name="Rahul Sharma"), db)
    assert r.tier == 2 and r.verified is False and r.needs_request
    assert len(r.candidates) >= 3  # the seeded common-name collision


def test_tier2_single_candidate_still_unverified(db):
    r = idmod.resolve(_m(name="Meena Iyer"), db)
    assert r.needs_request is True and r.verified is False and len(r.candidates) == 1


def test_pii_gate_blocks_unverified(db):
    unver = IdentityResolution(tier=2, customer_id="C-1001", verified=False)
    with pytest.raises(idmod.IdentityNotVerified):
        idmod.get_customer(unver, db)
    ver = IdentityResolution(tier=1, customer_id="C-1001", verified=True)
    assert idmod.get_customer(ver, db)["full_name"] == "Rahul Sharma"


def test_verify_second_factor(db):
    assert idmod.verify_second_factor(db, "C-1001", "registered_phone", "9130195075") is True
    assert idmod.verify_second_factor(db, "C-1001", "registered_phone", "9999999999") is False
    assert idmod.verify_second_factor(db, "C-1001", "policy_last4", "4426") is True


def test_rematch_with_identifier(db):
    r = idmod.rematch(_m(name="Rahul Sharma"), {"identifier": "3021434"},
                      candidates=["C-1001", "C-2001"], conn=db)
    assert r.tier == 1 and r.customer_id == "C-1001" and r.verified


def test_rematch_with_second_factor(db):
    r = idmod.rematch(_m(name="Rahul Sharma"),
                      {"second_factor": "9130195075", "second_factor_kind": "registered_phone"},
                      candidates=["C-1001", "C-2001", "C-2002"], conn=db)
    assert r.customer_id == "C-1001" and r.verified


def test_graph_ask_and_rematch_interrupt_resume(tmp_path, monkeypatch):
    from langgraph.types import Command

    from app.trace.store import get_store

    path = str(tmp_path / "identity.db")
    generate(path, n_filler=50)
    monkeypatch.setattr(settings, "identity_db_path", path)
    monkeypatch.setattr(settings, "trace_db_path", str(tmp_path / "trace.db"))
    monkeypatch.setattr(settings, "use_stub_llm", True)
    get_store.cache_clear()

    from app.graph import build_graph

    graph = build_graph()
    cfg = {"configurable": {"thread_id": "askcase"}}
    mention = {
        "mention_id": "app-1", "source": "mobile_app",
        "text": "Worst experience, my health claim is stuck for days, no one responds",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "sentiment": "negative", "author_name": "Rahul Sharma",
    }
    paused = asyncio.run(graph.ainvoke(
        {"mention": mention, "case_id": "askcase", "evidence": [], "iter": 0}, cfg))
    assert "__interrupt__" in paused  # durably paused at ask_identifier

    final = asyncio.run(graph.ainvoke(
        Command(resume={"second_factor": "9130195075", "second_factor_kind": "registered_phone"}),
        cfg))
    assert final["identity"]["customer_id"] == "C-1001"
    assert final["identity"]["verified"] is True
