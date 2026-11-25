"""LangGraph pipeline tests (agents mocked, so the suite stays offline)."""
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


def _identified(confidence=0.95):
    return IdentityResolutionResult(
        identified=True, confidence=confidence,
        candidates=[IdentityCandidate(lead_id="1014060140", score=confidence, matched_on=["policy_no"])],
    )


@pytest.fixture(autouse=True)
def _mock_agents(monkeypatch):
    monkeypatch.setattr(
        classifier, "classify",
        lambda content: (ClassificationResult(classification=Category.OTHER, confidence=0.5, reason="default"), settings.openai_model),
    )
    monkeypatch.setattr(
        responder, "synthesize_reply",
        lambda ctx: ("Thanks for reaching out — we'll be in touch.", settings.openai_model),
    )
    monkeypatch.setattr(
        responder, "synthesize_detail_request",
        lambda entry: ("Could you share your policy number so we can locate it?", settings.openai_model),
    )
    monkeypatch.setattr(
        extractor, "extract",
        lambda content: (ExtractionResult(insured_name=None, insurer_name=None, product=Product.OTHER,
                                          policy_no=None, plan_name=None, vehicle_registration_number=None),
                         settings.openai_model),
    )
    monkeypatch.setattr(resolver, "resolve", lambda extraction, entry: _identified())
    monkeypatch.setattr(
        rca, "run_rca",
        lambda lead_id, **kw: (RcaResult(case_summary="summary", root_cause="cause", confidence=0.7), settings.openai_rca_model),
    )


def _set_category(monkeypatch, category):
    monkeypatch.setattr(
        classifier, "classify",
        lambda content: (ClassificationResult(classification=category, confidence=0.9, reason="test"), settings.openai_model),
    )


def _set_resolution(monkeypatch, identified, confidence):
    res = _identified(confidence) if identified else IdentityResolutionResult(
        identified=False, confidence=confidence, candidates=[])
    monkeypatch.setattr(resolver, "resolve", lambda extraction, entry: res)


def _post(client, body):
    return client.post("/api/pipeline", json={"channel": "email", "from_address": "p@example.com", "body": body})


@pytest.mark.parametrize(
    "category, outcome, has_reply, has_extraction, has_resolution, has_rca",
    [
        (Category.SPAM, "dropped", False, False, False, False),
        (Category.NEWS, "dropped", False, False, False, False),
        (Category.APPRECIATION, "replied", True, False, False, False),
        (Category.FEEDBACK, "replied", True, False, False, False),
        (Category.LEAD, "replied", True, False, False, False),
        (Category.COMPLAINT, "rca_complete", False, True, True, True),
        (Category.QUERY, "rca_complete", False, True, True, True),
        (Category.OTHER, "rca_complete", False, True, True, True),
    ],
)
def test_pipeline_routes_by_category(
    client, monkeypatch, category, outcome, has_reply, has_extraction, has_resolution, has_rca
):
    _set_category(monkeypatch, category)
    r = _post(client, f"pipeline routing case for {category.value}")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["classification"]["classification"] == category.value
    assert data["outcome"] == outcome
    assert (data["reply"] is not None) == has_reply
    assert (data["extraction"] is not None) == has_extraction
    assert (data["resolution"] is not None) == has_resolution
    assert (data["rca"] is not None) == has_rca


@pytest.mark.parametrize(
    "identified, confidence, outcome, has_reply, has_rca",
    [
        (True, 0.95, "rca_complete", False, True),
        (False, 0.2, "info_requested", True, False),
        (False, 0.45, "needs_human", False, False),
        (False, 0.6, "needs_human", False, False),
    ],
)
def test_pipeline_resolution_branches(client, monkeypatch, identified, confidence, outcome, has_reply, has_rca):
    _set_category(monkeypatch, Category.COMPLAINT)
    _set_resolution(monkeypatch, identified, confidence)
    r = _post(client, f"resolution branch {outcome} {confidence}")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["outcome"] == outcome
    assert data["extraction"] is not None
    assert data["resolution"] is not None
    assert (data["reply"] is not None) == has_reply
    assert (data["rca"] is not None) == has_rca


@pytest.mark.parametrize("category", [Category.OTHER, Category.QUERY])
def test_unidentified_non_customer_goes_to_human_not_ask_details(client, monkeypatch, category):
    """A general mention / non-complaint with no policy identifiers must NOT be auto-asked
    for policy details when we can't identify them — it goes to human review instead."""
    _set_category(monkeypatch, category)
    _set_resolution(monkeypatch, identified=False, confidence=0.1)  # low conf: would have hit ask_details
    data = _post(client, f"general mention with no identifiers {category.value}").json()
    assert data["outcome"] == "needs_human"
    assert data["reply"] is None  # no "share your policy number" draft was generated


def test_unidentified_query_with_policy_details_asks_for_details(client, monkeypatch):
    """A non-complaint that DID surface a policy identifier is a locatable customer, so asking
    for details to finish identifying them is appropriate."""
    _set_category(monkeypatch, Category.QUERY)
    _set_resolution(monkeypatch, identified=False, confidence=0.1)
    monkeypatch.setattr(
        extractor, "extract",
        lambda content: (
            ExtractionResult(insured_name=None, insurer_name=None, product=Product.HEALTH,
                             policy_no="PB-123", plan_name=None, vehicle_registration_number=None),
            settings.openai_model,
        ),
    )
    data = _post(client, "query mentioning policy PB-123").json()
    assert data["outcome"] == "info_requested"
    assert data["reply"] is not None


def test_pipeline_dedup_short_circuits(client, monkeypatch):
    _set_category(monkeypatch, Category.COMPLAINT)
    body = "pipeline dedup short-circuit body"

    first = _post(client, body).json()
    assert first["is_duplicate"] is False
    assert first["outcome"] == "rca_complete"
    assert first["rca"] is not None

    second = _post(client, body).json()
    assert second["is_duplicate"] is True
    assert second["outcome"] == "duplicate"
    assert second["classification"] is None
    assert second["rca"] is None
    assert second["entry"]["id"] == first["entry"]["id"]


def test_mermaid_diagram_renders():
    import app.graph as graph_mod

    diagram = graph_mod.mermaid()
    for node in ("entry", "dedup", "classify", "respond", "extract", "resolve", "rca", "rca_reply", "ask_details", "human"):
        assert node in diagram
