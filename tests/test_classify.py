"""Classifier agent tests.

The real agent calls OpenAI, so tests replace it with a local fake (no network). The fake
maps a few keywords to categories purely so the endpoint/storage wiring can be asserted
deterministically — this lives in test code, not in the shipped classifier.
"""
import pytest
from fastapi.testclient import TestClient

import app.classifier as classifier
from app.config import settings
from app.main import app
from app.schemas import Category, ClassificationResult


def _fake_classify(content: str) -> tuple[ClassificationResult, str]:
    t = content.lower()
    if any(k in t for k in ("win ", "lottery", "free ", "click here", "prize", "congratulations")):
        cat = Category.SPAM
    elif any(k in t for k in ("thank", "excellent", "amazing", "kudos", "appreciate")):
        cat = Category.APPRECIATION
    elif any(k in t for k in ("pending", "no response", "refund", "delayed", "disappointed", "denied", "stuck")):
        cat = Category.COMPLAINT
    else:
        cat = Category.OTHER
    result = ClassificationResult(classification=cat, confidence=0.9, reason=f"fake: {cat.value}")
    return result, settings.openai_model


@pytest.fixture(autouse=True)
def _mock_classifier(monkeypatch):
    # Tests must never call the real OpenAI API.
    monkeypatch.setattr(classifier, "classify", _fake_classify)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _make_entry(client, body: str) -> str:
    r = client.post(
        "/api/entries",
        json={"channel": "email", "from_address": "u@example.com", "body": body},
    )
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


def test_classify_complaint(client):
    eid = _make_entry(client, "My health claim 3021434 has been pending for 10 days with no response.")
    r = client.post(f"/api/entries/{eid}/classify")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["entry_id"] == eid
    assert data["classification"] == "COMPLAINT"
    assert 0.0 <= data["confidence"] <= 1.0
    assert data["reason"]
    assert data["model"] == settings.openai_model


def test_classify_appreciation(client):
    eid = _make_entry(client, "Thank you team, excellent and quick claim settlement!")
    r = client.post(f"/api/entries/{eid}/classify")
    assert r.json()["classification"] == "APPRECIATION"


def test_classify_spam(client):
    eid = _make_entry(client, "Congratulations! You win a free lottery, click here to claim your prize now.")
    r = client.post(f"/api/entries/{eid}/classify")
    assert r.json()["classification"] == "SPAM"


def test_get_latest_classification(client):
    eid = _make_entry(client, "Refund not received after policy cancellation, very disappointed.")
    posted = client.post(f"/api/entries/{eid}/classify").json()
    got = client.get(f"/api/entries/{eid}/classification")
    assert got.status_code == 200
    assert got.json()["entry_id"] == eid
    assert got.json()["id"] == posted["id"]


def test_classify_unknown_entry_404(client):
    r = client.post("/api/entries/doesnotexist/classify")
    assert r.status_code == 404


def test_get_classification_before_any_404(client):
    eid = _make_entry(client, "Neutral note about miscellaneous things, nothing notable here zzz.")
    r = client.get(f"/api/entries/{eid}/classification")
    assert r.status_code == 404
