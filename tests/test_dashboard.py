"""Dashboard-facing endpoints: cases list, case detail, trace, analytics (agents mocked)."""
import pytest
from fastapi.testclient import TestClient

import app.classifier as classifier
import app.extractor as extractor
import app.rca as rca
import app.resolver as resolver
import app.responder as responder
from app.config import settings
from app.main import app
from app.schemas import (
    Category,
    ClassificationResult,
    ExtractionResult,
    IdentityCandidate,
    IdentityResolutionResult,
    Product,
    RcaResult,
)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def _mock(monkeypatch):
    monkeypatch.setattr(classifier, "classify",
                        lambda content: (ClassificationResult(classification=Category.COMPLAINT, confidence=0.9, reason="x"), settings.openai_model))
    monkeypatch.setattr(responder, "synthesize_reply", lambda ctx: ("hi", settings.openai_model))
    monkeypatch.setattr(responder, "synthesize_detail_request", lambda e: ("share details", settings.openai_model))
    monkeypatch.setattr(extractor, "extract",
                        lambda content: (ExtractionResult(insured_name=None, insurer_name="Aditya Birla", product=Product.HEALTH, policy_no="P1", plan_name=None, vehicle_registration_number=None), settings.openai_model))
    monkeypatch.setattr(resolver, "resolve",
                        lambda extraction, entry: IdentityResolutionResult(identified=True, confidence=0.95, candidates=[IdentityCandidate(lead_id="1014060140", score=0.95, matched_on=["policy_no"])]))
    monkeypatch.setattr(rca, "run_rca",
                        lambda lead_id, **kw: (RcaResult(case_summary="s", root_cause="rc", confidence=0.8), settings.openai_rca_model))


def test_dashboard_endpoints(client):
    r = client.post("/api/pipeline", json={"channel": "email", "from_address": "u@example.com",
                                           "body": "IRDAI complaint — claim fraud, legal action; policy P1"})
    assert r.status_code == 200, r.text
    data = r.json()
    eid = data["entry"]["id"]
    assert data["outcome"] == "rca_complete"

    cases = client.get("/api/cases").json()
    mine = next((c for c in cases if c["id"] == eid), None)
    assert mine is not None
    assert mine["category"] == "COMPLAINT"
    assert mine["priority_band"] in ("HIGH", "CRITICAL")
    assert mine["has_rca"] is True
    assert mine["outcome"] == "rca_complete"

    detail = client.get(f"/api/entries/{eid}/case").json()
    assert detail["classification"]["classification"] == "COMPLAINT"
    assert detail["rca"] is not None
    assert detail["priority_band"] in ("HIGH", "CRITICAL")
    assert detail["trace"] is not None and len(detail["trace"]["events"]) >= 5

    nodes = [e["node"] for e in client.get(f"/api/entries/{eid}/trace").json()["events"]]
    assert "classify" in nodes and "extract" in nodes and "resolve" in nodes and "rca" in nodes

    summary = client.get("/api/analytics/summary").json()
    assert summary["total"] >= 1
    assert summary["by_category"].get("COMPLAINT", 0) >= 1

    ts = client.get("/api/analytics/timeseries").json()
    assert isinstance(ts, list) and len(ts) >= 1


def test_cases_filter_by_category(client):
    client.post("/api/pipeline", json={"channel": "email", "from_address": "u2@example.com",
                                       "body": "IRDAI fraud legal action — second case policy P1"})
    complaints = client.get("/api/cases", params={"category": "COMPLAINT"}).json()
    assert complaints and all(c["category"] == "COMPLAINT" for c in complaints)
