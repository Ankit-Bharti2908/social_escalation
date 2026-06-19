from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.schemas import (
    CanonicalMention,
    CausalClaim,
    Product,
    RCAVerdict,
    TriageResult,
)
from app.trace.events import TraceEvent
from app.trace.store import TraceStore


def test_canonical_mention_defaults():
    m = CanonicalMention(mention_id="m1", source="twitter", text="hi",
                         created_at=datetime.now(timezone.utc))
    assert m.lang == "en"
    assert m.is_placeholder is False
    assert m.extracted_identifiers == []


def test_triage_result_severity_bounds():
    t = TriageResult(workable=True, severity=4)
    assert t.product == Product.UNKNOWN
    with pytest.raises(Exception):
        TriageResult(workable=True, severity=9)  # ge/le enforced on internal model


def test_verdict_round_trip():
    v = RCAVerdict(case_id="c1",
                   causal_chain=[CausalClaim(statement="x", cites=["EV-1"])])
    v2 = RCAVerdict(**v.model_dump())
    assert v2.causal_chain[0].cites == ["EV-1"]
    assert v2.status == "DRAFT"


def test_trace_store_round_trip(tmp_path):
    store = TraceStore(str(tmp_path / "t.db"))
    store.upsert_case("c1", status="triaged", product="health", severity=4)
    store.append_event(TraceEvent(case_id="c1", node="triage", phase="triage",
                                  kind="decision", summary="ok", evidence_ids=["EV-1"]))
    out = store.read_case("c1")
    assert out["case"]["status"] == "triaged"
    assert out["case"]["product"] == "health"
    assert out["events"][0]["evidence_ids"] == ["EV-1"]
    assert len(store.list_cases(product="health")) == 1
    assert store.list_cases(product="motor") == []
